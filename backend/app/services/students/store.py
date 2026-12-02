"""Persistence helpers for Students: the 7-day web-intel cache and purging
expired visitor data. Report rows hold resume text, so they must not outlive
expires_at (the plan's retention promise to visitors)."""
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from ...config import settings
from ...database import SessionLocal
from ... import models

REPORT_TTL = timedelta(days=7)
CACHE_TTL = timedelta(days=7)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    # SQLite hands back naive datetimes even for timezone=True columns.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def is_expired(expires_at: Optional[datetime]) -> bool:
    exp = _aware(expires_at)
    return exp is not None and exp <= utcnow()


def ip_hash(ip: str) -> str:
    """Salted hash so per-visitor quotas work without storing raw IPs."""
    salt = settings.JWT_SECRET_KEY or "fin-ai-students"
    return hashlib.sha256(f"{salt}:{ip}".encode()).hexdigest()[:32]


def cache_get(key: str) -> Optional[Any]:
    db = SessionLocal()
    try:
        row = db.get(models.WebIntelCache, key)
        if row is None or is_expired(row.expires_at):
            return None
        return row.payload
    finally:
        db.close()


def cache_set(key: str, payload: Any, ttl: timedelta = CACHE_TTL) -> None:
    db = SessionLocal()
    try:
        row = db.get(models.WebIntelCache, key)
        if row is None:
            row = models.WebIntelCache(key=key, payload=payload, expires_at=utcnow() + ttl)
            db.add(row)
        else:
            row.payload = payload
            row.created_at = utcnow()
            row.expires_at = utcnow() + ttl
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"[Students cache] write failed for {key}: {type(e).__name__}: {e}")
    finally:
        db.close()


def cached(key: str, fn: Callable[[], Any], ttl: timedelta = CACHE_TTL, cache_empty: bool = False) -> Any:
    """Return the cached value for key, or compute, store and return it.
    Empty results (a failed or quota-exhausted lookup) aren't cached unless
    cache_empty=True, so a transient outage doesn't stick for a week."""
    hit = cache_get(key)
    if hit is not None:
        return hit
    value = fn()
    if value or cache_empty:
        cache_set(key, value, ttl)
    return value


def purge_expired() -> int:
    """Delete expired reports (their resume versions cascade) and cache rows.
    Called opportunistically on each new report — no scheduler needed."""
    db = SessionLocal()
    try:
        now = utcnow()
        expired_ids = [r.id for r in db.query(models.StudentReport.id).filter(models.StudentReport.expires_at <= now)]
        if expired_ids:
            db.query(models.StudentResumeVersion).filter(
                models.StudentResumeVersion.report_id.in_(expired_ids)
            ).delete(synchronize_session=False)
            db.query(models.StudentReport).filter(models.StudentReport.id.in_(expired_ids)).delete(synchronize_session=False)
        n_cache = db.query(models.WebIntelCache).filter(models.WebIntelCache.expires_at <= now).delete(synchronize_session=False)
        db.commit()
        return len(expired_ids) + n_cache
    except Exception as e:
        db.rollback()
        print(f"[Students purge] failed: {type(e).__name__}: {e}")
        return 0
    finally:
        db.close()
