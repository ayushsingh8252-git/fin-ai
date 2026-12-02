"""Recruitment "Active Users Now" presence.

This is TTL-based heartbeat presence, not a persistent connection — a user
counts as active if they sent a heartbeat within the last
RECRUITMENT_PRESENCE_WINDOW_SECONDS, nothing more. Deliberately scoped to the
Recruitment/HiringFlow product only: recorded from the dedicated
POST /recruitment/analytics/presence/heartbeat endpoint the Recruitment
frontend calls while that product is open, never from the global
get_current_user dependency (api/deps.py) — that dependency fires for every
product on the platform, and would wrongly count someone using an unrelated
product as a Recruitment user.

Backed by the same Redis instance as services/cache.py, and follows the same
fail-open convention that module already established: if Redis is
unreachable, record_recruitment_presence() silently no-ops and
get_active_recruitment_user_count() reports has_data: False rather than a
fabricated 0 — "we can't measure this right now" is not the same claim as
"zero people are using the product," and callers (recruitment_analytics.py's
API layer, the frontend KPI tile) must be able to tell the two apart.

Data shape: one Redis sorted set, PRESENCE_KEY, member = user id (string),
score = last-seen Unix timestamp. A heartbeat is a plain ZADD, which is
naturally idempotent/self-updating for the same user (re-adding a member
just moves its score). A read first evicts anything older than the window
with ZREMRANGEBYSCORE, then ZCARD for the count — so the set is pruned on
every read rather than needing a separate cleanup job or per-member TTLs,
and never grows unbounded: at rest it can only ever hold as many members as
there are distinct users who heartbeated within the last window.
"""
import logging
import time
from typing import Optional

from ..config import settings
from .cache import get_redis_client

logger = logging.getLogger(__name__)

PRESENCE_KEY = "presence:recruitment"

_WARN_COOLDOWN_SECONDS = 60.0
_last_warned_at = 0.0


def _warn_once(message: str) -> None:
    """Same log-flood problem services/cache.py's get_redis_client() solves
    for connection attempts: Redis being down for a stretch shouldn't mean a
    warning on every single request in that window."""
    global _last_warned_at
    now = time.monotonic()
    if now - _last_warned_at > _WARN_COOLDOWN_SECONDS:
        logger.warning(message)
        _last_warned_at = now


def record_recruitment_presence(user_id: str, now: Optional[float] = None) -> None:
    """Best-effort heartbeat. Never raises — a failed presence write must
    never break the request (or page) that triggered it."""
    r = get_redis_client()
    if not r:
        return
    try:
        r.zadd(PRESENCE_KEY, {user_id: now if now is not None else time.time()})
    except Exception as e:
        _warn_once(f"[Presence] Failed to record recruitment heartbeat: {e}")


def get_active_recruitment_user_count(
    window_seconds: Optional[int] = None,
    now: Optional[float] = None,
) -> dict:
    """{"has_data": True, "active_users": N, "window_seconds": W} on a
    healthy Redis, or {"has_data": False, "active_users": None,
    "window_seconds": W} if Redis is unreachable — mirrors the has_data
    convention every other metric in services/recruitment_analytics.py
    already uses for "no real data yet" vs. a real zero."""
    window = window_seconds if window_seconds is not None else settings.RECRUITMENT_PRESENCE_WINDOW_SECONDS
    r = get_redis_client()
    if not r:
        return {"has_data": False, "active_users": None, "window_seconds": window}
    try:
        current = now if now is not None else time.time()
        cutoff = current - window
        r.zremrangebyscore(PRESENCE_KEY, "-inf", cutoff)
        count = r.zcard(PRESENCE_KEY)
        return {"has_data": True, "active_users": count, "window_seconds": window}
    except Exception as e:
        _warn_once(f"[Presence] Failed to read active recruitment user count: {e}")
        return {"has_data": False, "active_users": None, "window_seconds": window}
