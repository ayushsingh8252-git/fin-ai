"""Episodic memory — one row per finished session (Postgres, or the main DB
when Postgres is unreachable), queryable by subject (canonical cand:<id>
key, or an older raw email/phone key) so any agent can see a candidate's history
across products (e.g. Telephonic Agent can see a prior Screening Agent
session for the same person)."""
from datetime import datetime, timezone
from typing import Any, Optional

from .episodic_db import episodic_db_available, get_episodic_session, get_read_sessions
from .episodic_models import EpisodicMemory


def record_episode(
    session_id: str,
    agent_type: str,
    subject_id: str,
    role_title: Optional[str] = None,
    question_summary: Optional[str] = None,
    answer_summary: Optional[str] = None,
    transcript: Optional[list] = None,
    scores: Optional[dict] = None,
    sentiment: Optional[str] = None,
) -> bool:
    if not episodic_db_available():
        return False

    db = get_episodic_session()
    try:
        row = db.get(EpisodicMemory, session_id)
        if row is None:
            row = EpisodicMemory(id=session_id, agent_type=agent_type, subject_id=subject_id)
            db.add(row)

        row.role_title = role_title
        row.question_summary = question_summary
        row.answer_summary = answer_summary
        row.transcript = transcript or []
        row.scores = scores or {}
        row.sentiment = sentiment
        row.ended_at = datetime.now(timezone.utc)

        db.commit()
        return True
    except Exception as e:
        print(f"[Episodic Memory Error]: Failed to record session {session_id}: {e}")
        db.rollback()
        return False
    finally:
        db.close()


def _serialize(r: EpisodicMemory, with_transcript: bool = False) -> dict:
    out = {
        "session_id": r.id,
        "agent_type": r.agent_type,
        "subject_id": r.subject_id,
        "role_title": r.role_title,
        "question_summary": r.question_summary,
        "answer_summary": r.answer_summary,
        "scores": r.scores,
        "sentiment": r.sentiment,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "ended_at": r.ended_at.isoformat() if r.ended_at else None,
    }
    if with_transcript:
        out["transcript"] = r.transcript or []
    return out


def get_episodes_for_subject(
    subject_id: str, limit: int = 20, aliases: Optional[list] = None, with_transcript: bool = False
) -> list[dict]:
    """Episodes for one person, newest first, from every store (main DB +
    Postgres) and under every key they may have been written with. `aliases`
    defaults to memory.identity.subject_aliases(subject_id)."""
    if not subject_id:
        return []
    if aliases is None:
        from .identity import subject_aliases

        aliases = subject_aliases(subject_id)
    keys = list(dict.fromkeys([subject_id, *aliases]))

    found: dict[str, dict] = {}
    for db in get_read_sessions():
        try:
            rows = (
                db.query(EpisodicMemory)
                .filter(EpisodicMemory.subject_id.in_(keys))
                .order_by(EpisodicMemory.started_at.desc())
                .limit(limit)
                .all()
            )
            for r in rows:
                found.setdefault(r.id, _serialize(r, with_transcript))
        except Exception as e:
            print(f"[Episodic Memory Error]: Failed to fetch episodes: {type(e).__name__}")
        finally:
            db.close()
    episodes = sorted(found.values(), key=lambda e: e.get("ended_at") or e.get("started_at") or "", reverse=True)
    return episodes[:limit]


def delete_episodes_for_subject(keys: list) -> int:
    """Removes every episode stored under any of `keys`, from every store.
    Returns how many rows were deleted (governance: delete-everywhere)."""
    if not keys:
        return 0
    deleted = 0
    for db in get_read_sessions():
        try:
            deleted += db.query(EpisodicMemory).filter(EpisodicMemory.subject_id.in_(list(keys))).delete(synchronize_session=False)
            db.commit()
        except Exception as e:
            db.rollback()
            print(f"[Episodic Memory Error]: delete failed: {type(e).__name__}")
        finally:
            db.close()
    return deleted


def purge_episodes_older_than(cutoff) -> int:
    """Retention: deletes episodes that ended (or started) before `cutoff`."""
    from sqlalchemy import or_, and_

    deleted = 0
    for db in get_read_sessions():
        try:
            deleted += db.query(EpisodicMemory).filter(
                or_(EpisodicMemory.ended_at < cutoff,
                    and_(EpisodicMemory.ended_at.is_(None), EpisodicMemory.started_at < cutoff))
            ).delete(synchronize_session=False)
            db.commit()
        except Exception as e:
            db.rollback()
            print(f"[Episodic Memory Error]: purge failed: {type(e).__name__}")
        finally:
            db.close()
    return deleted
