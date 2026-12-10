"""Recruitment workflow engine: real steps, saved state, recruiter approval.

What changed from the old in-request runner:
  * Every step does real work. "Integrity Check" starts real fraud scans and
    "Dispatch Invitations" really creates screening sessions and emails the
    candidates. Before, those steps only counted rows and reported
    "prepared".
  * Runs execute in the background (Celery, or a local thread when the
    broker is down), not inside the HTTP request.
  * Each step's status and output are committed as soon as it finishes, so
    a run interrupted by a crash or restart resumes from its first
    unfinished step (resume_run, and recover_interrupted_runs at startup)
    instead of starting over.
  * Decision steps sit behind an "approval" step. The run stops in
    status "awaiting_approval" until a recruiter approves (or rejects) it.
    Stage changes then happen in that recruiter's name, which matches
    recruitment_service's rule that only a person makes hiring decisions.

Run statuses: queued, running, awaiting_approval, completed, failed, cancelled.
Step statuses: pending, running, awaiting_approval, completed, failed, skipped.
"""
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import models
from ..database import SessionLocal
from ..models import Application, Candidate, Role, User
from . import recruitment_service as rs

logger = logging.getLogger(__name__)

APPROVAL = "approval"

WORKFLOW_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "auto_shortlist",
        "name": "Auto-Screen & Shortlist",
        "description": "Finds candidates scoring above the threshold, runs fraud scans on them, then shortlists them once a recruiter approves.",
        "icon": "Zap",
        "default_params": {"min_score": 75},
        "steps": [
            {"name": "Filter Criteria", "action": "filter_candidates"},
            {"name": "Integrity Check", "action": "queue_scans"},
            {"name": "Recruiter Approval", "action": APPROVAL},
            {"name": "Shortlist Matching", "action": "transition_shortlisted"},
        ],
    },
    {
        "id": "fraud_check_all",
        "name": "Deep Integrity Audit",
        "description": "Runs multi-signal fraud, duplicate identity and prompt-injection analysis on every resume in the job, then flags suspicious applications.",
        "icon": "ShieldAlert",
        "default_params": {"recheck_existing": False},
        "steps": [
            {"name": "Run Integrity Scans", "action": "queue_scans"},
            {"name": "Tag Suspicious Applications", "action": "tag_suspicious"},
        ],
    },
    {
        "id": "screening_campaign",
        "name": "Screening Campaign",
        "description": "Finds shortlisted candidates without an interview, then, once a recruiter approves, creates AI screening sessions and emails each candidate an invite.",
        "icon": "Send",
        "default_params": {"max_candidates": 20},
        "steps": [
            {"name": "Identify Shortlisted", "action": "find_candidates"},
            {"name": "Recruiter Approval", "action": APPROVAL},
            {"name": "Dispatch Invitations", "action": "send_invites"},
        ],
    },
]


class WorkflowError(Exception):
    """A user-facing reason a workflow action cannot happen."""


def get_template(template_id: str) -> Optional[Dict[str, Any]]:
    return next((t for t in WORKFLOW_TEMPLATES if t["id"] == template_id), None)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def serialize_run(run: models.WorkflowRun) -> Dict[str, Any]:
    steps = sorted(run.steps, key=lambda s: s.step_index)
    return {
        "id": run.id,
        "job_id": run.job_id,
        "workflow_type": run.workflow_type,
        "title": run.title,
        "status": run.status,
        "total_steps": run.total_steps,
        "completed_steps": run.completed_steps,
        "current_step_name": run.current_step_name,
        "summary": run.summary,
        "parameters": run.parameters or {},
        "results": run.results or {},
        "error": run.error,
        "created_at": _iso(run.created_at),
        "updated_at": _iso(run.updated_at),
        "steps": [{
            "id": s.id, "step_index": s.step_index, "name": s.name, "action": s.action,
            "status": s.status, "error": s.error, "output": s.output_data or {},
            "started_at": _iso(s.started_at), "completed_at": _iso(s.completed_at),
        } for s in steps],
    }


# ── Lifecycle ────────────────────────────────────────────────────────────

def create_run(db: Session, user: User, template_id: str, job_id: Optional[str], parameters: Dict[str, Any]) -> models.WorkflowRun:
    tmpl = get_template(template_id)
    if not tmpl:
        raise WorkflowError(f"Workflow template '{template_id}' not found.")
    job = rs.get_job_for_user(db, user, job_id, rs.ACTION_ANALYZE) if job_id else None
    if not job_id:
        rs.require_permission(user, rs.ACTION_ANALYZE)

    params = {**tmpl.get("default_params", {}), **(parameters or {})}
    run = models.WorkflowRun(
        id=str(uuid.uuid4()), job_id=job_id, workflow_type=template_id,
        title=f"{tmpl['name']} — {job.title if job else 'All Jobs'}",
        status="queued", total_steps=len(tmpl["steps"]), completed_steps=0,
        current_step_name=tmpl["steps"][0]["name"], parameters=params, results={},
        triggered_by=user.id,
    )
    db.add(run)
    for idx, step in enumerate(tmpl["steps"]):
        db.add(models.WorkflowStep(
            id=str(uuid.uuid4()), run_id=run.id, step_index=idx,
            name=step["name"], action=step["action"], status="pending",
        ))
    db.commit()
    db.refresh(run)
    return run


_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="workflow-run")


def dispatch_run(run_id: str) -> str:
    """Queues a run on Celery, falling back to a local thread when the broker
    is unavailable. Returns "celery" or "local"."""
    try:
        from ..worker import workflow_run_task

        workflow_run_task.delay(run_id)
        return "celery"
    except Exception as exc:
        logger.warning("[workflow] Celery dispatch failed (%s); running %s locally", exc, run_id)
    _executor.submit(execute_run, run_id)
    return "local"


def approve_run(db: Session, run: models.WorkflowRun, user: User, approved: bool, note: Optional[str] = None) -> models.WorkflowRun:
    rs.require_permission(user, rs.ACTION_DECIDE)
    if run.status != "awaiting_approval":
        raise WorkflowError("This run is not waiting for approval.")
    step = next((s for s in sorted(run.steps, key=lambda s: s.step_index) if s.status == "awaiting_approval"), None)
    if step is None:
        raise WorkflowError("This run has no approval step waiting.")
    step.output_data = {"approved": approved, "decided_by": user.id, "decided_by_email": user.email,
                        "note": (note or "")[:500], "decided_at": _iso(_now())}
    step.completed_at = _now()
    if approved:
        step.status = "completed"
        run.completed_steps = (run.completed_steps or 0) + 1
        run.status = "queued"
        run.results = {**(run.results or {}), "approved_by": user.id}
    else:
        step.status = "skipped"
        run.status = "cancelled"
        run.summary = f"Rejected at approval by {user.email or user.id}." + (f" Note: {note}" if note else "")
        for s in run.steps:
            if s.status == "pending":
                s.status = "skipped"
    db.commit()
    db.refresh(run)
    return run


def resume_run(db: Session, run: models.WorkflowRun, user: User) -> models.WorkflowRun:
    """Restarts a failed or interrupted run from its first unfinished step."""
    rs.require_permission(user, rs.ACTION_ANALYZE)
    if run.status not in ("failed", "running", "queued"):
        raise WorkflowError(f"A {run.status} run cannot be resumed.")
    for s in run.steps:
        if s.status in ("failed", "running"):
            s.status = "pending"
            s.error = None
    run.status = "queued"
    run.error = None
    db.commit()
    db.refresh(run)
    return run


def recover_interrupted_runs(older_than_seconds: int = 120) -> int:
    """Startup hook: re-dispatches runs left in queued/running by a restart."""
    db = SessionLocal()
    try:
        cutoff = _now() - timedelta(seconds=older_than_seconds)
        runs = (
            db.query(models.WorkflowRun)
            .filter(models.WorkflowRun.status.in_(("queued", "running")))
            .all()
        )
        stale = []
        for r in runs:
            updated = r.updated_at or r.created_at
            if updated is not None and updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
            if updated is None or updated <= cutoff:
                stale.append(r.id)
        for run_id in stale:
            dispatch_run(run_id)
        return len(stale)
    except Exception as e:
        logger.warning("[workflow] recovery scan failed: %s", e)
        return 0
    finally:
        db.close()


# ── Execution ────────────────────────────────────────────────────────────

def execute_run(run_id: str) -> Dict[str, Any]:
    """Runs steps in order from the first unfinished one. Stops at an
    approval step that has not been decided. Safe to call again on the same
    run: finished steps are skipped and each action is idempotent."""
    db = SessionLocal()
    try:
        run = db.get(models.WorkflowRun, run_id)
        if run is None:
            return {"status": "missing"}
        if run.status in ("completed", "cancelled", "awaiting_approval"):
            return {"status": run.status}
        run.status = "running"
        db.commit()

        actor = db.get(User, run.triggered_by) if run.triggered_by else None
        for step in sorted(run.steps, key=lambda s: s.step_index):
            if step.status in ("completed", "skipped"):
                continue
            run.current_step_name = step.name
            if step.action == APPROVAL:
                step.status = "awaiting_approval"
                step.started_at = step.started_at or _now()
                run.status = "awaiting_approval"
                run.summary = _approval_summary(run)
                db.commit()
                return {"status": "awaiting_approval"}

            step.status = "running"
            step.started_at = _now()
            db.commit()
            handler = _ACTIONS.get(step.action)
            try:
                if handler is None:
                    raise WorkflowError(f"Unknown step action {step.action!r}.")
                approver = _approver(db, run) or actor
                output = handler(db, run, approver)
            except Exception as exc:
                db.rollback()
                step.status = "failed"
                step.error = str(exc)[:1000]
                run.status = "failed"
                run.error = f"{step.name}: {exc}"[:1000]
                db.commit()
                logger.error("[workflow] run %s step %s failed: %s", run_id, step.action, exc)
                return {"status": "failed", "error": str(exc)}
            step.output_data = output
            step.status = "completed"
            step.completed_at = _now()
            run.completed_steps = sum(1 for s in run.steps if s.status == "completed")
            run.results = {**(run.results or {}), step.action: output}
            db.commit()

        run.status = "completed"
        run.current_step_name = None
        run.summary = _final_summary(run)
        db.commit()
        return {"status": "completed"}
    finally:
        db.close()


def _approver(db: Session, run: models.WorkflowRun) -> Optional[User]:
    uid = (run.results or {}).get("approved_by")
    return db.get(User, uid) if uid else None


def _apps(db: Session, run: models.WorkflowRun) -> List[Application]:
    q = db.query(Application)
    if run.job_id:
        q = q.filter(Application.job_id == run.job_id)
    return q.all()


def _ids_from(run: models.WorkflowRun, action: str, key: str) -> Optional[List[str]]:
    return ((run.results or {}).get(action) or {}).get(key)


def _filter_candidates(db: Session, run: models.WorkflowRun, user: Optional[User]) -> Dict[str, Any]:
    min_score = float((run.parameters or {}).get("min_score", 75))
    apps = _apps(db, run)
    eligible = [a for a in apps if a.match_score is not None and a.match_score >= min_score
                and a.stage in (rs.STAGE_PROCESSING, rs.STAGE_APPLIED, rs.STAGE_SCREENING)]
    return {"total_candidates": len(apps), "eligible_count": len(eligible), "min_score": min_score,
            "application_ids": [a.id for a in eligible]}


def _start_fraud_scan(db: Session, app: Application, cand: Candidate) -> str:
    """Creates and runs (or queues) one fraud scan. Returns its status."""
    import os

    content_type = rs.fraud_content_type(cand.resume_file_path)
    if not cand.resume_file_path or not os.path.isfile(cand.resume_file_path) or content_type is None:
        return "unsupported"
    scan_id = str(uuid.uuid4())
    scan = models.FraudScan(id=scan_id, filename=cand.resume_filename or "resume",
                            file_path=cand.resume_file_path, content_type=content_type, status="scanning")
    db.add(scan)
    app.fraud_scan_id = scan_id
    db.commit()
    try:
        from ..worker import fraud_scan_application_task

        fraud_scan_application_task.delay(app.id, scan_id)
        return "queued"
    except Exception:
        pass
    from .fraud_orchestrator import run_scan_sync

    try:
        scan.result = run_scan_sync(scan_id, cand.resume_file_path, content_type)
        scan.status = "complete"
    except Exception as exc:
        scan.status = "error"
        scan.result = {"error": str(exc)}
    db.commit()
    rs.record_activity(
        db, candidate_id=cand.id, application_id=app.id, job_id=app.job_id,
        event_type="candidate.fraud_scanned", actor_type=rs.ACTOR_AI,
        summary=f"Fraud scan completed by workflow — status: {scan.status}",
        payload={"fraud_scan_id": scan_id, "status": scan.status}, dedupe_key=f"fraud_scan:{scan_id}",
    )
    db.commit()
    return scan.status


def _queue_scans(db: Session, run: models.WorkflowRun, user: Optional[User]) -> Dict[str, Any]:
    ids = _ids_from(run, "filter_candidates", "application_ids")
    apps = [a for a in _apps(db, run) if ids is None or a.id in ids]
    recheck = bool((run.parameters or {}).get("recheck_existing"))
    counts: Dict[str, int] = {}
    for a in apps:
        if a.fraud_scan_id and not recheck:
            counts["already_scanned"] = counts.get("already_scanned", 0) + 1
            continue
        cand = db.get(Candidate, a.candidate_id)
        status = _start_fraud_scan(db, a, cand) if cand else "unsupported"
        counts[status] = counts.get(status, 0) + 1
    return {"applications": len(apps), **counts}


def _tag_suspicious(db: Session, run: models.WorkflowRun, user: Optional[User]) -> Dict[str, Any]:
    flagged, pending = [], 0
    for a in _apps(db, run):
        if not a.fraud_scan_id:
            continue
        scan = db.get(models.FraudScan, a.fraud_scan_id)
        if not scan or scan.status != "complete":
            pending += 1
            continue
        result = scan.result or {}
        verdict = result.get("verdict")
        if verdict in ("likely_fraudulent", "needs_review"):
            flagged.append(a.id)
            rs.record_activity(
                db, candidate_id=a.candidate_id, application_id=a.id, job_id=a.job_id,
                event_type="candidate.flagged_suspicious", actor_type=rs.ACTOR_AI,
                summary=f"Flagged by integrity audit: {verdict.replace('_', ' ')} (risk {result.get('risk_score')})",
                payload={"fraud_scan_id": scan.id, "verdict": verdict, "risk_score": result.get("risk_score")},
                dedupe_key=f"flagged:{scan.id}",
            )
    db.commit()
    return {"flagged_count": len(flagged), "still_scanning": pending, "application_ids": flagged}


def _transition_shortlisted(db: Session, run: models.WorkflowRun, user: Optional[User]) -> Dict[str, Any]:
    if user is None:
        raise WorkflowError("Shortlisting needs the approving recruiter, and none is recorded.")
    ids = _ids_from(run, "filter_candidates", "application_ids") or []
    shortlisted, skipped = 0, []
    for a in _apps(db, run):
        if a.id not in ids:
            continue
        try:
            if a.stage == rs.STAGE_PROCESSING:
                rs.transition_stage(db, a, rs.STAGE_APPLIED, actor_type=rs.ACTOR_AI, reason="Processed by workflow")
            if a.stage in (rs.STAGE_APPLIED, rs.STAGE_SCREENING):
                rs.transition_stage(db, a, rs.STAGE_SHORTLISTED, actor_type=rs.ACTOR_HR, actor_user=user,
                                    reason=f"Approved workflow auto-shortlist (run {run.id[:8]})",
                                    dedupe_key=f"wf:{run.id}:{a.id}:shortlist")
                shortlisted += 1
            else:
                skipped.append({"application_id": a.id, "reason": f"now in {a.stage}"})
        except rs.InvalidTransition as e:
            skipped.append({"application_id": a.id, "reason": str(e)})
        db.commit()
    return {"shortlisted_count": shortlisted, "skipped": skipped}


def _find_candidates(db: Session, run: models.WorkflowRun, user: Optional[User]) -> Dict[str, Any]:
    limit = int((run.parameters or {}).get("max_candidates", 20))
    apps = [a for a in _apps(db, run) if a.stage == rs.STAGE_SHORTLISTED and not a.screening_session_id]
    chosen = apps[:limit]
    return {"found": len(apps), "selected": len(chosen), "application_ids": [a.id for a in chosen]}


def _send_invites(db: Session, run: models.WorkflowRun, user: Optional[User]) -> Dict[str, Any]:
    ids = _ids_from(run, "find_candidates", "application_ids") or []
    sent, created_unsent, skipped = 0, 0, []
    for app_id in ids:
        app = db.get(Application, app_id)
        if app is None:
            continue
        try:
            out = rs.create_screening_invite(db, app, actor_type=rs.ACTOR_HR if user else rs.ACTOR_AI,
                                             actor_user_id=user.id if user else None)
            if out["email_sent"]:
                sent += 1
            else:
                created_unsent += 1
        except ValueError as e:
            skipped.append({"application_id": app_id, "reason": str(e)})
    return {"emails_sent": sent, "sessions_created_email_failed": created_unsent, "skipped": skipped}


_ACTIONS: Dict[str, Callable[[Session, models.WorkflowRun, Optional[User]], Dict[str, Any]]] = {
    "filter_candidates": _filter_candidates,
    "queue_scans": _queue_scans,
    "tag_suspicious": _tag_suspicious,
    "transition_shortlisted": _transition_shortlisted,
    "find_candidates": _find_candidates,
    "send_invites": _send_invites,
}


def _approval_summary(run: models.WorkflowRun) -> str:
    r = run.results or {}
    if "filter_candidates" in r:
        f = r["filter_candidates"]
        return f"Waiting for recruiter approval to shortlist {f.get('eligible_count', 0)} candidate(s) scoring ≥ {f.get('min_score')}."
    if "find_candidates" in r:
        return f"Waiting for recruiter approval to email {r['find_candidates'].get('selected', 0)} screening invite(s)."
    return "Waiting for recruiter approval."


def _final_summary(run: models.WorkflowRun) -> str:
    r = run.results or {}
    parts = []
    if "transition_shortlisted" in r:
        parts.append(f"shortlisted {r['transition_shortlisted'].get('shortlisted_count', 0)}")
    if "queue_scans" in r:
        q = r["queue_scans"]
        done = q.get("complete", 0) + q.get("queued", 0) + q.get("error", 0)
        parts.append(f"started {done} fraud scan(s)")
    if "tag_suspicious" in r:
        parts.append(f"flagged {r['tag_suspicious'].get('flagged_count', 0)} suspicious")
    if "send_invites" in r:
        s = r["send_invites"]
        parts.append(f"emailed {s.get('emails_sent', 0)} invite(s)")
        if s.get("sessions_created_email_failed"):
            parts.append(f"{s['sessions_created_email_failed']} invite email(s) failed")
    return ("Completed: " + ", ".join(parts) + ".") if parts else "Completed."
