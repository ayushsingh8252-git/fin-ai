"""Job description generator (roadmap #14).

Turns a recruiter's short brief (title + notes) into a structured job
description the job form can be prefilled with. The recruiter still reviews
and saves it; nothing is published from here. When the LLM is unavailable
this raises instead of returning a template that looks AI-written.
"""
from typing import Any, Dict, List, Optional

from . import hiring_policy
from .llm_service import generate_json_resilient as generate_json

JD_SYSTEM_INSTRUCTION = """You write clear, inclusive, job-related job descriptions for recruiters.
Use ONLY the facts the recruiter gives; where they give none (salary, benefits, company name), leave it out rather than inventing it.
Avoid biased or exclusionary wording (no age, gender, "rockstar", "young", "native speaker" unless a real requirement).
Return ONLY a JSON object with this exact shape:
{
  "title": "<clean job title>",
  "summary": "<2-3 sentence overview of the role>",
  "responsibilities": ["<concrete responsibility>", "..."],
  "must_have_skills": ["<skill>", "..."],
  "preferred_skills": ["<skill>", "..."],
  "min_experience_years": <number or null>,
  "qualifications": ["<qualification>", "..."],
  "jd_text": "<the full job description as plain text with headings: Overview, Responsibilities, Requirements, Nice to have>"
}
4-8 responsibilities, 3-8 must-have skills, 0-6 preferred skills.
Skills are short names of 1-3 words (e.g. "Python", "PostgreSQL", "REST APIs"), never sentences; put longer requirements in qualifications."""


class JDGenerationError(Exception):
    pass


def _clean_list(value: Any, limit: int) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for v in value:
        s = str(v or "").strip()
        if s and s.lower() not in {o.lower() for o in out}:
            out.append(s[:120])
    return out[:limit]


def generate_job_description(
    title: str,
    notes: Optional[str] = None,
    department: Optional[str] = None,
    location: Optional[str] = None,
    seniority: Optional[str] = None,
    must_have_skills: Optional[List[str]] = None,
) -> Dict[str, Any]:
    brief = [f"Job title: {title.strip()}"]
    if seniority:
        brief.append(f"Seniority: {seniority}")
    if department:
        brief.append(f"Department: {department}")
    if location:
        brief.append(f"Location: {location}")
    if must_have_skills:
        brief.append(f"Skills the recruiter requires: {', '.join(must_have_skills)}")
    if notes:
        brief.append(f"Recruiter notes:\n{notes.strip()}")
    # #24: the company's own uploaded hiring policy, so the draft follows it.
    policies = hiring_policy.hiring_policies(extra_terms=[title, department or ""], limit=5)
    brief.append(hiring_policy.prompt_block(policies))
    try:
        result = generate_json("\n".join(brief), JD_SYSTEM_INSTRUCTION)
    except Exception as e:
        raise JDGenerationError(f"The AI service could not generate a job description right now ({type(e).__name__}).") from e
    if not isinstance(result, dict) or not str(result.get("jd_text") or "").strip():
        raise JDGenerationError("The AI service returned an empty job description. Try again.")

    try:
        years = result.get("min_experience_years")
        years = None if years in (None, "") else max(0.0, min(60.0, float(years)))
    except (TypeError, ValueError):
        years = None
    must = _clean_list(result.get("must_have_skills"), 10)
    for s in must_have_skills or []:  # the recruiter's own requirements always survive
        if s.strip() and s.strip().lower() not in {m.lower() for m in must}:
            must.append(s.strip())
    return {
        "title": str(result.get("title") or title).strip()[:200],
        "summary": str(result.get("summary") or "").strip(),
        "responsibilities": _clean_list(result.get("responsibilities"), 10),
        "must_have_skills": must,
        "preferred_skills": _clean_list(result.get("preferred_skills"), 8),
        "min_experience_years": years,
        "qualifications": _clean_list(result.get("qualifications"), 8),
        "jd_text": str(result["jd_text"]).strip()[:20000],
        "generated_by": "ai",
        "policy_refs": policies,
    }
