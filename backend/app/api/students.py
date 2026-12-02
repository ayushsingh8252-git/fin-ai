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
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..rate_limit import limiter
from ..services.llm_service import generate_json_resilient as generate_json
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
