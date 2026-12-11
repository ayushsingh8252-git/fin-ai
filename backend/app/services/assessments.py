"""Technical assessments (roadmap #7).

Before this, the platform could draft a take-home assignment and email it,
but had no way to receive the work back or grade it. Now:

  1. create_assessment() drafts the role-specific assignment (existing
     hiring_service.generate_assignment), stores it with an unguessable
     submission token and, optionally, emails the candidate the brief plus
     a link to submit.
  2. The candidate submits through the public link (no sign-in) either a
     public GitHub repository URL or pasted code. A recruiter can also
     record a submission on the candidate's behalf.
  3. evaluate_submission() grades it with services/code_evaluator.py and
     stores the result; its score feeds ranking and skill verification.
"""
import json
import re
import secrets
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..models import Application, Candidate
from . import code_evaluator, recruitment_service as rs

SOURCE_EXTENSIONS = (".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".cpp", ".cc", ".c", ".rb", ".cs", ".kt")
SKIP_DIRS = ("node_modules/", "venv/", ".venv/", "dist/", "build/", "vendor/", "__pycache__/", ".git/", "migrations/")
MAX_REPO_FILES = 8
MAX_REPO_BYTES = 60_000
_GITHUB_RE = re.compile(r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?(?:$|[?#])")


class AssessmentError(Exception):
    pass


def submit_link(token: str) -> str:
    return f"{settings.FRONTEND_BASE_URL.rstrip('/')}/assessment/{token}"


def serialize(a: "models.AssessmentSubmission", include_token: bool = False) -> Dict[str, Any]:
    out = {
        "id": a.id, "application_id": a.application_id, "candidate_id": a.candidate_id, "job_id": a.job_id,
        "status": a.status, "assignment": a.assignment or {}, "kind": a.kind, "language": a.language,
        "repo_url": a.repo_url, "score": a.score, "evaluation": a.evaluation,
        "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
        "evaluated_at": a.evaluated_at.isoformat() if a.evaluated_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }
    if include_token:
        out["submit_link"] = submit_link(a.token)
    return out


def create_assessment(db: Session, app: Application, user, requirement: Optional[str] = None,
                      test_cases: Optional[List[Dict[str, str]]] = None, send_email: bool = True) -> Tuple[Any, bool]:
    from .email_service import send_assignment_email
    from .hiring_service import generate_assignment

    job = db.get(models.Role, app.job_id)
    cand = db.get(Candidate, app.candidate_id)
    brief = (requirement or "").strip() or rs.build_requirement_text(job) if job else (requirement or "")
    assignment = generate_assignment(brief, job.title if job else "the open role")
    if test_cases:
        assignment["test_cases"] = [{"input": str(t.get("input", "")), "expected_output": str(t.get("expected_output", ""))}
                                    for t in test_cases[:20]]
    row = models.AssessmentSubmission(
        id=str(uuid.uuid4()), application_id=app.id, candidate_id=app.candidate_id, job_id=app.job_id,
        token=secrets.token_urlsafe(24), status="sent", assignment=assignment, created_by=user.id if user else None,
    )
    db.add(row)
    db.commit()

    emailed = False
    if send_email and cand and cand.email:
        link = submit_link(row.token)
        emailed, _err = send_assignment_email(cand.email, cand.name or "there", job.title if job else "the role",
                                              {**assignment, "submission": f"{assignment.get('submission', 'Code')} — submit here: {link}"})
    rs.record_activity(
        db, candidate_id=app.candidate_id, application_id=app.id, job_id=app.job_id,
        event_type="candidate.assessment_sent", actor_type=rs.ACTOR_HR, actor_user_id=user.id if user else None,
        summary=f"Assessment '{assignment.get('title')}' created" + (" and emailed" if emailed else " (not emailed)"),
        payload={"assessment_id": row.id, "emailed": emailed}, dedupe_key=f"assessment:{row.id}",
    )
    db.commit()
    return row, emailed


def _github_get(url: str, raw: bool = False) -> bytes:
    headers = {"User-Agent": "fin-ai-assessment", "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json"}
    token = getattr(settings, "GITHUB_TOKEN", "") or ""
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as resp:
        return resp.read()


def fetch_github_code(repo_url: str) -> Tuple[str, str, List[str]]:
    """The main source files of a public GitHub repo, concatenated with file
    headers. Returns (code, language, file paths). Read-only GitHub API calls."""
    m = _GITHUB_RE.match((repo_url or "").strip())
    if not m:
        raise AssessmentError("That is not a GitHub repository URL (expected https://github.com/<owner>/<repo>).")
    owner, repo = m.group(1), m.group(2)
    try:
        meta = json.loads(_github_get(f"https://api.github.com/repos/{owner}/{repo}"))
        branch = meta.get("default_branch") or "main"
        tree = json.loads(_github_get(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"))
    except urllib.error.HTTPError as e:
        raise AssessmentError("The repository could not be read. Is it public?" if e.code in (403, 404)
                              else f"GitHub returned an error ({e.code}).")
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise AssessmentError(f"GitHub could not be reached ({type(e).__name__}).")

    files = [t for t in tree.get("tree", []) if t.get("type") == "blob" and t["path"].endswith(SOURCE_EXTENSIONS)
             and not any(d in t["path"] for d in SKIP_DIRS) and (t.get("size") or 0) < 40_000]
    files.sort(key=lambda t: (t["path"].count("/"), "test" in t["path"].lower(), -(t.get("size") or 0)))
    chunks, used, total = [], [], 0
    for t in files[:MAX_REPO_FILES * 2]:
        if len(used) >= MAX_REPO_FILES or total >= MAX_REPO_BYTES:
            break
        try:
            body = _github_get(f"https://api.github.com/repos/{owner}/{repo}/contents/{t['path']}?ref={branch}", raw=True)
        except Exception:
            continue
        text = body.decode("utf-8", errors="replace")[: MAX_REPO_BYTES - total]
        chunks.append(f"# ===== {t['path']} =====\n{text}")
        used.append(t["path"])
        total += len(text)
    if not chunks:
        raise AssessmentError("No source code files were found in the repository.")
    exts = [p.rsplit(".", 1)[-1] for p in used]
    language = code_evaluator.detect_language("", f"x.{max(set(exts), key=exts.count)}")
    return "\n\n".join(chunks), language, used


def record_submission(db: Session, row, kind: str, content: str, language: Optional[str] = None) -> Any:
    if row.status in ("submitted", "evaluated") and row.kind:
        raise AssessmentError("This assessment has already been submitted.")
    content = (content or "").strip()
    if kind == "github":
        code, detected, paths = fetch_github_code(content)
        row.repo_url = content
        row.code = code
        row.language = language or detected
        row.files = paths
    elif kind == "code":
        if not content:
            raise AssessmentError("No code was submitted.")
        row.code = content[: code_evaluator.MAX_CODE_CHARS]
        row.language = language or code_evaluator.detect_language(content)
    else:
        raise AssessmentError("Submit a GitHub repository URL or paste code.")
    row.kind = kind
    row.status = "submitted"
    row.submitted_at = datetime.now(timezone.utc)
    db.commit()
    rs.record_activity(
        db, candidate_id=row.candidate_id, application_id=row.application_id, job_id=row.job_id,
        event_type="candidate.assessment_submitted", actor_type=rs.ACTOR_SYSTEM,
        summary=f"Assessment submitted ({'GitHub repo' if kind == 'github' else 'code'})",
        payload={"assessment_id": row.id, "kind": kind}, dedupe_key=f"assessment_submitted:{row.id}",
    )
    db.commit()
    return row


def evaluate_submission(db: Session, row) -> Any:
    if not row.code:
        raise AssessmentError("Nothing has been submitted for this assessment yet.")
    a = row.assignment or {}
    task = f"{a.get('title', '')}\n" + "\n".join(f"- {r}" for r in a.get("requirements") or [])
    result = code_evaluator.evaluate_code(task, row.code, row.language, a.get("test_cases") or [])
    row.evaluation = result
    row.score = result.get("overall_score")
    row.status = "evaluated"
    row.evaluated_at = datetime.now(timezone.utc)
    db.commit()
    rs.record_activity(
        db, candidate_id=row.candidate_id, application_id=row.application_id, job_id=row.job_id,
        event_type="candidate.assessment_evaluated", actor_type=rs.ACTOR_AI,
        summary=f"Assessment evaluated: {row.score if row.score is not None else 'no score'}/100"
        + ("" if result.get("test_verified") else " (code not executed)"),
        payload={"assessment_id": row.id, "score": row.score, "signals_used": result.get("signals_used")},
        dedupe_key=f"assessment_evaluated:{row.id}:{row.evaluated_at.isoformat()}",
    )
    db.commit()
    return row
