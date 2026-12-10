"""One memory key per person.

Agents used to key memory by whatever contact detail they had: the Screening
Agent by email, the Telephonic Agent by phone number. The same candidate
ended up as two unrelated memory subjects, so neither agent could see the
other's history.

resolve_subject() maps an email and/or phone to `cand:<Candidate.id>` when the
person is a known Candidate (matched on the same normalized email_key /
phone_key the recruitment dedup matcher uses), and otherwise to the
normalized contact detail itself. subject_aliases() returns every key the
person's memory may have been written under, including the old raw keys, so
history recorded before this change is still found.
"""
from typing import List, Optional

CANDIDATE_PREFIX = "cand:"


def _norm_email(email: Optional[str]) -> Optional[str]:
    from ..services.recruitment_service import normalize_email

    return normalize_email(email) if email and "@" in email else None


def _norm_phone(phone: Optional[str]) -> Optional[str]:
    from ..services.recruitment_service import normalize_phone

    return normalize_phone(phone) if phone else None


def _find_candidate(db, email_key: Optional[str], phone_key: Optional[str]):
    from ..models import Candidate

    if email_key:
        hit = db.query(Candidate).filter(Candidate.email_key == email_key).first()
        if hit:
            return hit
    if phone_key:
        return db.query(Candidate).filter(Candidate.phone_key == phone_key).first()
    return None


def _split(contact: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """A bare subject string is either an email or a phone number."""
    if not contact:
        return None, None
    contact = contact.strip()
    return (contact, None) if "@" in contact else (None, contact)


def resolve_subject(email: Optional[str] = None, phone: Optional[str] = None, db=None) -> str:
    """The canonical memory key for a person. Never raises: on any lookup
    failure it falls back to the normalized contact detail."""
    if email and not phone and "@" not in email:
        email, phone = _split(email)
    email_key, phone_key = _norm_email(email), _norm_phone(phone)
    own_session = db is None
    try:
        if own_session:
            from ..database import SessionLocal

            db = SessionLocal()
        cand = _find_candidate(db, email_key, phone_key)
        if cand:
            return f"{CANDIDATE_PREFIX}{cand.id}"
    except Exception as e:
        print(f"[Memory Identity Warning]: candidate lookup failed: {type(e).__name__}")
    finally:
        if own_session and db is not None:
            db.close()
    return email_key or phone_key or (email or phone or "unknown").strip()


def subject_aliases(subject_id: str, db=None) -> List[str]:
    """Every key this person's memory may be stored under: the canonical
    `cand:` key plus raw and normalized email and phone. Order: canonical first."""
    if not subject_id:
        return []
    keys: List[str] = [subject_id]
    own_session = db is None
    try:
        if own_session:
            from ..database import SessionLocal

            db = SessionLocal()
        from ..models import Candidate

        if subject_id.startswith(CANDIDATE_PREFIX):
            cand = db.get(Candidate, subject_id[len(CANDIDATE_PREFIX):])
        else:
            email, phone = _split(subject_id)
            cand = _find_candidate(db, _norm_email(email), _norm_phone(phone))
            if not cand:
                keys += [k for k in (_norm_email(email), _norm_phone(phone)) if k]
        if cand:
            keys += [f"{CANDIDATE_PREFIX}{cand.id}", cand.email, cand.email_key, cand.phone, cand.phone_key]
    except Exception as e:
        print(f"[Memory Identity Warning]: alias lookup failed: {type(e).__name__}")
    finally:
        if own_session and db is not None:
            db.close()
    seen, out = set(), []
    for k in keys:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out
