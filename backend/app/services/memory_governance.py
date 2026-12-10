"""Memory governance: erase a candidate everywhere, and retention purges.

A candidate's data lives in up to five places: the main SQL database
(candidate, applications, interviews, transcripts, scans, messages),
episodic memory (Postgres or the main DB), semantic memory (Pinecone),
graph memory (SQL) and working memory (Redis, which expires on its own
within the session TTL). Before this module there was no way to remove a
person from all of them, which privacy law (India's DPDP Act, GDPR) requires
on request.

erase_candidate(scope="memory") removes only agent memory (episodic,
semantic, graph). scope="all" also deletes the candidate's SQL records and
stored files (resume, interview recordings). Every function returns counts
per store so the caller can show exactly what was removed. Nothing here
logs names, emails or phone numbers.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import models
from ..memory import episodic_memory, graph_memory, identity, semantic_memory

logger = logging.getLogger(__name__)


def _remove_file(path: Optional[str]) -> int:
    try:
        if path and os.path.isfile(path):
            os.remove(path)
            return 1
    except OSError as e:
        logger.warning("[governance] could not delete a stored file: %s", type(e).__name__)
    return 0


def _memory_keys(cand: models.Candidate) -> List[str]:
    keys = identity.subject_aliases(f"{identity.CANDIDATE_PREFIX}{cand.id}")
    return [k for k in keys if k]


def erase_memory_for_keys(keys: List[str]) -> Dict[str, Any]:
    return {
        "episodic_episodes": episodic_memory.delete_episodes_for_subject(keys),
        # -1 means Pinecone was unreachable: facts may remain there.
        "semantic_facts": semantic_memory.delete_facts_for_entities(keys),
        "graph_nodes": graph_memory.delete_nodes([f"candidate:{k}" for k in keys]),
    }


def erase_candidate(db: Session, candidate_id: str, scope: str = "memory") -> Dict[str, Any]:
    if scope not in ("memory", "all"):
        raise ValueError("scope must be 'memory' or 'all'")
    cand = db.get(models.Candidate, candidate_id)
    if cand is None:
        raise LookupError("Candidate not found.")

    keys = _memory_keys(cand)
    report: Dict[str, Any] = {"candidate_id": candidate_id, "scope": scope, "memory": erase_memory_for_keys(keys)}
    if scope == "memory":
        return report

    counts: Dict[str, int] = {}

    def _count(name: str, n: int) -> None:
        counts[name] = counts.get(name, 0) + (n or 0)

    apps = db.query(models.Application).filter(models.Application.candidate_id == cand.id).all()
    app_ids = [a.id for a in apps]
    scan_ids = [a.fraud_scan_id for a in apps if a.fraud_scan_id]
    session_ids = {a.screening_session_id for a in apps if a.screening_session_id}
    if cand.email:
        session_ids |= {s.id for s in db.query(models.ScreeningSession.id).filter(models.ScreeningSession.email == cand.email)}
    interviews = db.query(models.Interview).filter(models.Interview.candidate_id == cand.id).all()
    session_ids |= {i.screening_session_id for i in interviews if i.screening_session_id}
    call_ids = {i.call_record_id for i in interviews if i.call_record_id}
    phone_variants = [p for p in {cand.phone, cand.phone_key} if p]
    if cand.phone_key:
        for c in db.query(models.CallRecord).filter(models.CallRecord.to_number.like(f"%{cand.phone_key}")):
            call_ids.add(c.id)
    session_ids, call_ids = list(session_ids), list(call_ids)

    def _delete(model, *conds) -> int:
        return db.query(model).filter(or_(*conds)).delete(synchronize_session=False)

    if session_ids:
        _count("interview_audio_events", _delete(models.InterviewAudioEvent,
               models.InterviewAudioEvent.candidate_id == cand.id, models.InterviewAudioEvent.session_id.in_(session_ids)))
        _count("speaker_baselines", _delete(models.InterviewSpeakerBaseline, models.InterviewSpeakerBaseline.session_id.in_(session_ids)))
    analyses = db.query(models.InterviewBehavioralAnalysis).filter(or_(
        models.InterviewBehavioralAnalysis.candidate_id == cand.id,
        models.InterviewBehavioralAnalysis.session_id.in_(session_ids or [""]),
    )).all()
    for a in analyses:
        _count("files_deleted", _remove_file(a.recording_path))
        db.delete(a)
    _count("behavioral_analyses", len(analyses))
    conds = [models.ScreeningResult.session_id.in_(session_ids or [""]), models.ScreeningResult.call_id.in_(call_ids or [""])]
    _count("screening_results", _delete(models.ScreeningResult, *conds))
    _count("offers", _delete(models.Offer, models.Offer.candidate_id == cand.id))
    _count("interviews", _delete(models.Interview, models.Interview.candidate_id == cand.id))
    _count("activities", _delete(models.CandidateActivity, models.CandidateActivity.candidate_id == cand.id))
    uploads = db.query(models.ResumeUpload).filter(models.ResumeUpload.candidate_id == cand.id).all()
    for u in uploads:
        if u.stored_path != cand.resume_file_path:
            _count("files_deleted", _remove_file(u.stored_path))
        db.delete(u)
    _count("resume_uploads", len(uploads))
    _count("applications", _delete(models.Application, models.Application.candidate_id == cand.id) if app_ids else 0)
    if scan_ids:
        for s in db.query(models.FraudScan).filter(models.FraudScan.id.in_(scan_ids)):
            if s.file_path != cand.resume_file_path:
                _count("files_deleted", _remove_file(s.file_path))
        _count("identity_records", _delete(models.IdentityRecord, models.IdentityRecord.id.in_(scan_ids)))
        _count("fraud_scans", _delete(models.FraudScan, models.FraudScan.id.in_(scan_ids)))
    if session_ids:
        _count("screening_sessions", _delete(models.ScreeningSession, models.ScreeningSession.id.in_(session_ids)))
    if call_ids:
        _count("call_records", _delete(models.CallRecord, models.CallRecord.id.in_(call_ids)))
    if phone_variants and cand.phone_key:
        _count("whatsapp_messages", _delete(models.WhatsAppMessage,
               models.WhatsAppMessage.to_number.like(f"%{cand.phone_key}"),
               models.WhatsAppMessage.from_number.like(f"%{cand.phone_key}")))
    if cand.email:
        _count("score_cards", _delete(models.CandidateScoreCard, models.CandidateScoreCard.email == cand.email))
    _count("files_deleted", _remove_file(cand.resume_file_path))
    db.delete(cand)
    _count("candidates", 1)
    db.commit()
    report["records"] = counts
    logger.info("[governance] erased candidate %s (scope=all): %s", candidate_id, counts)
    return report


def purge_memory_older_than(days: int) -> Dict[str, Any]:
    """Retention: deletes episodic memory older than `days`. Semantic facts
    are keyed per person, not per date, so they are removed with erase_candidate."""
    if days <= 0:
        raise ValueError("days must be positive")
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    return {"days": days, "cutoff": cutoff.isoformat(), "episodic_episodes": episodic_memory.purge_episodes_older_than(cutoff)}
