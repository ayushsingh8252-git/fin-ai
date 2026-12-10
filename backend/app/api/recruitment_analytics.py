"""Recruitment Analytics API — /api/v1/recruitment/analytics/*.

Thin wrapper over services/recruitment_analytics.py, which does the actual
aggregation. Mounted (see main.py) behind the same blanket auth guard as
every other router, then additionally gated per-endpoint by
ACTION_VIEW_ANALYTICS — hr_admin, recruiter and hiring_manager can see
workspace-wide usage numbers; interviewer cannot (same boundary
ACTION_VIEW_TIMELINE already draws for the candidate audit trail).

The two /presence/* endpoints are the exception to that gating: they back
services/presence.py's "Active Users Now" heartbeat. POST /presence/heartbeat
is gated by plain ACTION_VIEW instead — any signed-in recruitment user (not
just roles allowed to *see* analytics) should be countable as present, the
same way an interviewer's page views still count toward web analytics on
most products even though they can't open the analytics dashboard.
GET /active-now (the aggregate count) stays behind ACTION_VIEW_ANALYTICS
like every other metric here, and exposes nothing but a number — no user
ids, emails or names ever leave services/presence.py's Redis sorted set
through this route.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..services import presence
from ..services import recruitment_analytics as analytics
from ..services import recruitment_service as rs
from .deps import get_current_user

router = APIRouter(prefix="/recruitment/analytics", tags=["recruitment-analytics"])

DaysParam = Query(default=30, ge=1, le=365)


def _require_analytics_access(user: User) -> None:
    rs.require_permission(user, rs.ACTION_VIEW_ANALYTICS)


@router.get("/overview")
def get_overview(
    days: int = DaysParam,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_analytics_access(user)
    return analytics.overview(db, days=days)


@router.get("/trends")
def get_trends(
    days: int = DaysParam,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_analytics_access(user)
    return analytics.trends(db, days=days)


@router.get("/breakdown")
def get_breakdown(
    days: int = DaysParam,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_analytics_access(user)
    return analytics.breakdown(db, days=days)


@router.get("/activity")
def get_recent_activity(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_analytics_access(user)
    return {"items": analytics.recent_activity(db, limit=limit)}


@router.post("/presence/heartbeat")
def post_presence_heartbeat(user: User = Depends(get_current_user)):
    # ACTION_VIEW, not ACTION_VIEW_ANALYTICS: being counted as "present" in
    # Recruitment shouldn't require permission to see the analytics
    # dashboard — an interviewer using the product is still using it.
    rs.require_permission(user, rs.ACTION_VIEW)
    presence.record_recruitment_presence(user.id)
    return {"success": True}


@router.get("/active-now")
def get_active_now(user: User = Depends(get_current_user)):
    _require_analytics_access(user)
    return presence.get_active_recruitment_user_count()


@router.get("/funnel")
def get_funnel(
    days: int = Query(default=90, ge=1, le=365),
    job_id: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Hiring funnel: candidates reaching each stage, stage-to-stage
    conversion, average days spent per stage and the slowest stage."""
    _require_analytics_access(user)
    if job_id:
        rs.get_job_for_user(db, user, job_id, rs.ACTION_VIEW)
    return analytics.hiring_funnel(db, days=days, job_id=job_id)
