"""Students — the sign-in-free half of Fin AI (For HR | For Students).

Deliberately NOT behind main.py's auth guard: the Students page is an open
demo anyone can try without an account. Protection is per-IP rate limiting
(rate_limit.py) on every route here, and every visitor-supplied URL goes
through web_service.fetch_public_page(), which refuses non-public addresses.

Phase 1: job context — turns a JD link or pasted JD plus an optional company
URL into clean JD text, role title and company name, shared by Mock Interview
and (Phase 2) the Interview Ready report.
"""
import asyncio
import json
import os
import re
import tempfile
import uuid
from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import models
from ..database import SessionLocal
from ..rate_limit import client_ip, limiter
from ..services.llm_service import generate_json_resilient as generate_json
from ..services.parsing import parse_pdf
from ..services.students import pipeline, store
from ..services.students.render import resume_docx, resume_pdf
from ..services.students.review import ReportInput
from ..services.students.tailor import tailor_resume
from ..services.web_service import PageFetchError, fetch_public_page

router = APIRouter(prefix="/students", tags=["students"])

MAX_JD_CHARS = 12000
MAX_COMPANY_CHARS = 6000

JOB_CONTEXT_SYSTEM_INSTRUCTION = """You read a job posting (and optionally text from the company's website) and pull out facts. Use ONLY what the text says — if something isn't stated, return an empty string. Never guess.
Return ONLY a JSON object with this exact shape:
{
  "role_title": "<the job title being hired for>",
  "company_name": "<the hiring company's name>",
  "jd_clean": "<the job description itself — responsibilities, requirements, qualifications, location, experience — with navigation, cookie banners, unrelated listings and boilerplate removed. Keep the original wording; do not summarize.>",
  "company_summary": "<2-3 sentences: what the company does, from the company text; empty string if no company text was given>"
}"""


class JobContextRequest(BaseModel):
    jd_url: Optional[str] = Field(default=None, max_length=2000)
    jd_text: Optional[str] = Field(default=None, max_length=40000)
    company_url: Optional[str] = Field(default=None, max_length=2000)


class CompanyOut(BaseModel):
    name: str
    url: Optional[str] = None
    summary: str = ""


class JobContextResponse(BaseModel):
    role_title: str
    company_name: str
    jd_text: str
    jd_source: str  # "pasted" | "direct" | "tavily_extract"
    company: Optional[CompanyOut] = None
    warnings: List[str] = []


async def _fetch(url: str) -> dict:
    return await run_in_threadpool(fetch_public_page, url)


@router.post("/job-context", response_model=JobContextResponse)
@limiter.limit("10/minute;60/day")
async def job_context(request: Request, payload: JobContextRequest) -> JobContextResponse:
    jd_url = (payload.jd_url or "").strip()
    jd_pasted = (payload.jd_text or "").strip()
    company_url = (payload.company_url or "").strip()
    if not jd_url and not jd_pasted:
        raise HTTPException(status_code=400, detail="Add a job description link or paste the job description.")

    warnings: List[str] = []
    jd_task = _fetch(jd_url) if (jd_url and not jd_pasted) else None
    company_task = _fetch(company_url) if company_url else None
    results = await asyncio.gather(
        *(t for t in (jd_task, company_task) if t is not None), return_exceptions=True,
    )
    results_iter = iter(results)
    jd_page = next(results_iter) if jd_task else None
    company_page = next(results_iter) if company_task else None

    if isinstance(jd_page, PageFetchError):
        raise HTTPException(status_code=422, detail=f"Job link: {jd_page}")
    if isinstance(jd_page, Exception):
        raise HTTPException(status_code=422, detail="Job link: couldn't read that page. Paste the text instead.")
    if isinstance(company_page, Exception):
        msg = str(company_page) if isinstance(company_page, PageFetchError) else "couldn't read that page"
        warnings.append(f"Company website: {msg}")
        company_page = None

    raw_jd = jd_pasted or jd_page["text"]
    jd_source = "pasted" if jd_pasted else jd_page["method"]

    prompt = f"JOB POSTING TEXT:\n{raw_jd[:MAX_JD_CHARS]}"
    if company_page:
        prompt += f"\n\nCOMPANY WEBSITE TEXT ({company_page['url']}):\n{company_page['text'][:MAX_COMPANY_CHARS]}"
    try:
        extracted = await run_in_threadpool(generate_json, prompt, JOB_CONTEXT_SYSTEM_INSTRUCTION)
        if not isinstance(extracted, dict):
            raise ValueError("not a JSON object")
    except Exception as e:
        print(f"[Students job-context] extraction failed: {type(e).__name__}: {e}")
        extracted = {}
        warnings.append("Couldn't auto-detect the role and company — please fill them in.")

    jd_clean = str(extracted.get("jd_clean") or "").strip()
    # A pasted JD is already what the visitor wants used; a fetched page gets
    # the cleaned version unless the model returned something implausibly short.
    jd_text = raw_jd if jd_pasted or len(jd_clean) < 200 else jd_clean
    company_name = str(extracted.get("company_name") or "").strip()[:120]

    company = None
    if company_page or company_name:
        company = CompanyOut(
            name=company_name or (company_page or {}).get("title", "")[:120],
            url=company_page["url"] if company_page else None,
            summary=str(extracted.get("company_summary") or "").strip()[:800],
        )

    return JobContextResponse(
        role_title=str(extracted.get("role_title") or "").strip()[:120],
        company_name=company_name,
        jd_text=jd_text[:MAX_JD_CHARS],
        jd_source=jd_source,
        company=company,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Phase 2 — Interview Ready report.
# The report id is a long random token and is the only access control (same
# model as interview invite links): anyone with the link can view it, nobody
# can list or guess others'. Reports and their resume text expire after 7
# days (services/students/store.py).
# ---------------------------------------------------------------------------

MAX_RESUME_BYTES = 10 * 1024 * 1024
MIN_RESUME_CHARS = 200
MAX_REPORTS_PER_IP_PER_DAY = 15
REPORT_ID_RE = re.compile(r"^[a-f0-9]{32}$")


def _extract_resume_text(content: bytes) -> str:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(content)
        path = tmp.name
    try:
        return "\n".join(b["text"] for b in parse_pdf(path)).strip()
    finally:
        if os.path.exists(path):
            os.remove(path)


def _load_report(report_id: str) -> models.StudentReport:
    if not REPORT_ID_RE.match(report_id or ""):
        raise HTTPException(status_code=404, detail="Report not found.")
    db = SessionLocal()
    try:
        report = db.get(models.StudentReport, report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Report not found.")
        if store.is_expired(report.expires_at):
            raise HTTPException(status_code=410, detail="This report has expired (reports are kept for 7 days).")
        db.expunge(report)
        return report
    finally:
        db.close()


def _report_out(report: models.StudentReport) -> dict:
    return {
        "id": report.id,
        "status": report.status,
        "role_title": report.role_title,
        "company_name": report.company_name,
        "company_url": report.company_url,
        "resume_filename": report.resume_filename,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "expires_at": report.expires_at.isoformat() if report.expires_at else None,
        "sections": report.sections or {},
        "section_order": pipeline.SECTION_ORDER,
    }


@router.post("/reports", status_code=201)
@limiter.limit("6/hour;15/day")
async def create_report(
    request: Request,
    resume: UploadFile = File(...),
    role_title: str = Form(..., max_length=160),
    jd_text: str = Form(..., max_length=40000),
    company_name: str = Form("", max_length=160),
    company_url: str = Form("", max_length=2000),
):
    if not (resume.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload your resume as a PDF.")
    content = await resume.read(MAX_RESUME_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The resume file is empty.")
    if len(content) > MAX_RESUME_BYTES:
        raise HTTPException(status_code=413, detail="The resume is over 10 MB.")
    if not role_title.strip():
        raise HTTPException(status_code=400, detail="Add the role you're applying for.")
    if len(jd_text.strip()) < 80:
        raise HTTPException(status_code=400, detail="Add the job description (at least a few lines) so the report can match against it.")

    try:
        resume_text = await run_in_threadpool(_extract_resume_text, content)
    except Exception as e:
        print(f"[Students report] PDF parse failed: {type(e).__name__}: {e}")
        raise HTTPException(status_code=422, detail="Couldn't open that PDF. Try exporting it again from your editor.")
    if len(resume_text) < MIN_RESUME_CHARS:
        raise HTTPException(
            status_code=422,
            detail="Couldn't read text from your resume — it may be a scanned image. Export it as a text PDF (e.g. from Word or Google Docs).",
        )

    await run_in_threadpool(store.purge_expired)
    visitor = store.ip_hash(client_ip(request))
    db = SessionLocal()
    try:
        since = store.utcnow() - timedelta(days=1)
        recent = db.query(models.StudentReport).filter(
            models.StudentReport.ip_hash == visitor, models.StudentReport.created_at >= since,
        ).count()
        if recent >= MAX_REPORTS_PER_IP_PER_DAY:
            raise HTTPException(status_code=429, detail="You've reached today's free report limit. Please try again tomorrow.")
        report = models.StudentReport(
            id=uuid.uuid4().hex,
            status="pending",
            role_title=role_title.strip()[:160],
            company_name=company_name.strip()[:160] or None,
            company_url=company_url.strip()[:2000] or None,
            jd_text=jd_text.strip(),
            resume_text=resume_text,
            resume_filename=(resume.filename or "")[:200],
            sections={},
            ip_hash=visitor,
            expires_at=store.utcnow() + store.REPORT_TTL,
        )
        db.add(report)
        db.commit()
        return {"id": report.id}
    finally:
        db.close()


@router.get("/reports/{report_id}")
async def get_report(report_id: str):
    return _report_out(_load_report(report_id))


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/reports/{report_id}/stream")
async def stream_report(report_id: str):
    """Server-Sent Events: one `section` event per finished section (saved
    ones replay first), then `done`. Starts the run if it isn't running."""
    report = _load_report(report_id)
    state = pipeline.ensure_run(report.id, report.status, report.sections)

    async def events():
        async for item in pipeline.follow(state):
            if item[0] == "section":
                yield _sse("section", {"name": item[1], "data": item[2]})
            elif item[0] == "keepalive":
                yield ": keepalive\n\n"
            else:
                yield _sse("done", {})

    return StreamingResponse(
        events(), media_type="text/event-stream",
        # nginx would otherwise buffer the whole stream and deliver it at the end.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/reports/{report_id}/resume-versions")
@limiter.limit("5/hour;12/day")
async def new_resume_version(request: Request, report_id: str):
    """Generates another tailored version (v2, v3…) — earlier ones are kept."""
    report = _load_report(report_id)
    kw = (report.sections or {}).get("keywords") or {}
    if "must_have" not in kw:
        raise HTTPException(status_code=409, detail="The report is still being prepared — try again in a moment.")
    inp = ReportInput(role_title=report.role_title, jd_text=report.jd_text, resume_text=report.resume_text,
                      company_name=report.company_name or "", company_url=report.company_url or "")
    try:
        result = await run_in_threadpool(
            tailor_resume, inp, kw,
            "Produce a fresh alternative version: vary the wording, ordering and emphasis from a typical first draft while following every rule.",
        )
    except Exception as e:
        print(f"[Students report] new resume version failed: {type(e).__name__}: {e}")
        raise HTTPException(status_code=503, detail="Couldn't generate a new version right now. Please try again.")
    payload = await run_in_threadpool(pipeline.save_resume_version, report.id, result)
    await run_in_threadpool(pipeline.save_section, report.id, "tailored_resume", payload)
    return payload


@router.get("/reports/{report_id}/resume/{version}.{fmt}")
async def download_resume(report_id: str, version: int, fmt: str):
    if fmt not in ("pdf", "docx"):
        raise HTTPException(status_code=404, detail="Unknown format.")
    report = _load_report(report_id)
    db = SessionLocal()
    try:
        row = db.query(models.StudentResumeVersion).filter(
            models.StudentResumeVersion.report_id == report.id, models.StudentResumeVersion.version == version,
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="That resume version doesn't exist.")
        content = (row.content or {}).get("content") or {}
    finally:
        db.close()

    base = re.sub(r"[^A-Za-z0-9]+", "_", f"{content.get('name') or 'Resume'}_{report.role_title}").strip("_")[:80]
    if fmt == "pdf":
        data = await run_in_threadpool(resume_pdf, content)
        media = "application/pdf"
    else:
        data = await run_in_threadpool(resume_docx, content)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content=data, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{base}_v{version}.{fmt}"'})
