"""Section A — a resume tailored to one job, with factual integrity enforced
in code, not just requested in the prompt:

- skills not present in the original resume are removed (and reported, so
  Section D can suggest learning them instead);
- experience / education entries whose company or school isn't in the
  original are removed;
- every bullet must carry a `source` line from the original; a bullet is kept
  only if all its numbers appear in the original AND it either quotes its
  source or is clearly reworded from the resume's own words;
- summary/headline sentences that introduce new numbers are dropped.

Keyword coverage before → after is computed by text_match, not estimated.
"""
import re
from typing import Any, Dict, List, Tuple

from ..llm_service import generate_json_resilient as generate_json
from . import text_match as tm
from .review import ReportInput

MIN_BULLET_OVERLAP = 0.5

TAILOR_SYSTEM = """You rewrite a candidate's resume so it is strongly aligned with ONE target job — for an applicant tracking system (ATS) and a recruiter. You may ONLY reword, reorder, regroup and emphasise facts that are already in the original resume.

HARD RULES — the result is checked automatically and anything that breaks them is deleted:
- Never add an employer, school, job title, project, certification, skill, tool, date or number that isn't in the original resume.
- Use the job's wording for things the candidate genuinely has (e.g. resume says "built APIs with FastAPI", JD says "RESTful services" → "Built RESTful services with FastAPI").
- Every bullet must include "source": the original resume line it is based on, copied word-for-word.
- Lead each bullet with a strong action verb; keep numbers exactly as in the original.
- Order skills and bullets so the ones most relevant to the job come first; drop content that is irrelevant to this job if space is tight.
- ALWAYS keep every education entry and every certification from the original — never drop them.

Return ONLY JSON:
{
  "name": "<candidate name from the resume>",
  "contact_line": "<email | phone | city | LinkedIn/GitHub, as in the resume>",
  "headline": "<one line, e.g. 'Backend Engineer · Python, FastAPI, PostgreSQL' — only skills from the resume>",
  "summary": "<2-3 sentences aimed at this job, only facts from the resume>",
  "skills": [{"group": "<e.g. Languages, Backend, Cloud & DevOps, Tools>", "items": ["<skill from the resume>"]}],
  "experience": [{"title": "", "company": "", "dates": "", "location": "", "bullets": [{"text": "", "source": ""}]}],
  "projects": [{"name": "", "tech": "<comma-separated, from the resume>", "bullets": [{"text": "", "source": ""}]}],
  "education": [{"degree": "", "school": "", "dates": "", "details": "<e.g. CGPA, from the resume>"}],
  "certifications": ["<only if in the resume>"],
  "achievements": [{"text": "", "source": ""}]
}"""


def _s(v: Any, n: int = 300) -> str:
    return str(v or "").strip()[:n]


def _sentences(text: str) -> List[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


class _Checker:
    def __init__(self, resume_text: str):
        self.norm = tm.normalize(resume_text)
        self.compact = tm.compact(resume_text)
        self.kept = 0
        self.removed: List[str] = []

    def bullet_ok(self, text: str, source: str) -> bool:
        if not text:
            return False
        if not tm.numbers_supported(text, self.compact):
            return False
        if source and tm.quote_in_text(source, self.norm):
            return True
        return tm.token_overlap(text, self.norm) >= MIN_BULLET_OVERLAP

    def bullets(self, items: Any, limit: int = 8) -> List[Dict[str, str]]:
        out = []
        for b in items if isinstance(items, list) else []:
            if isinstance(b, str):
                b = {"text": b, "source": ""}
            if not isinstance(b, dict):
                continue
            text, source = _s(b.get("text"), 400), _s(b.get("source"), 400)
            if self.bullet_ok(text, source):
                self.kept += 1
                out.append({"text": text, "verified_source": bool(source and tm.quote_in_text(source, self.norm))})
            elif text:
                self.removed.append(text)
        return out[:limit]

    def text_ok(self, text: str, absent_skills: List[str]) -> str:
        """Keep only sentences whose numbers are all in the original and that
        don't claim a job keyword the resume doesn't have."""
        return " ".join(
            s for s in _sentences(text)
            if tm.numbers_supported(s, self.compact) and not any(tm.contains_term(tm.normalize(s), k) for k in absent_skills)
        )

    def headline_ok(self, text: str, absent_skills: List[str]) -> str:
        """'Title · skill, skill' — drop listed skills the resume lacks; keep the title."""
        if not text or not tm.numbers_supported(text, self.compact):
            return ""

        def claims_absent(s: str) -> bool:
            n = tm.normalize(s)
            return any(tm.contains_term(n, k) for k in absent_skills)

        m = re.search(r"\s*[·|•]\s*", text)
        title, rest = (text[:m.start()], text[m.end():]) if m else (text, "")
        items = [i.strip() for i in rest.split(",") if i.strip() and not claims_absent(i)]
        title = "" if claims_absent(title) else title.strip()
        return " · ".join(x for x in (title, ", ".join(items)) if x)

    def has_skill(self, item: str) -> bool:
        """A skill counts if the resume names it, or names every word of it
        ("AWS IAM" is backed by a resume line "AWS (EC2, S3, IAM, VPC)")."""
        if tm.contains_term(self.norm, item):
            return True
        words = [w for w in tm.normalize(item).split() if len(w) >= 2]
        return len(words) >= 2 and all(tm.contains_term(self.norm, w) for w in words)

    def appears(self, name: str) -> bool:
        n = tm.normalize(name)
        return bool(n) and (n in self.norm or tm.token_overlap(name, self.norm) >= 0.75)


def validate(raw: Dict[str, Any], resume_text: str, job_keywords: List[str] = ()) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Returns (clean_content, integrity_report). job_keywords the resume
    doesn't contain may not be claimed in the headline or summary either."""
    chk = _Checker(resume_text)
    absent = [k for k in job_keywords if not tm.contains_term(chk.norm, k)]
    skills_removed: List[str] = []
    entries_removed: List[str] = []

    skills = []
    for g in raw.get("skills") if isinstance(raw.get("skills"), list) else []:
        if not isinstance(g, dict):
            continue
        items = []
        for it in g.get("items") if isinstance(g.get("items"), list) else []:
            it = _s(it, 60)
            if not it:
                continue
            if chk.has_skill(it):
                if it.lower() not in {x.lower() for x in items}:
                    items.append(it)
            else:
                skills_removed.append(it)
        if items:
            skills.append({"group": _s(g.get("group"), 40) or "Skills", "items": items[:15]})

    experience = []
    for e in raw.get("experience") if isinstance(raw.get("experience"), list) else []:
        if not isinstance(e, dict):
            continue
        company = _s(e.get("company"), 120)
        if company and not chk.appears(company):
            entries_removed.append(company)
            continue
        bullets = chk.bullets(e.get("bullets"))
        if not bullets and not company:
            continue
        experience.append({
            "title": _s(e.get("title"), 120), "company": company,
            "dates": _s(e.get("dates"), 60), "location": _s(e.get("location"), 80), "bullets": bullets,
        })

    projects = []
    for p in raw.get("projects") if isinstance(raw.get("projects"), list) else []:
        if not isinstance(p, dict):
            continue
        name = _s(p.get("name"), 120)
        if name and not chk.appears(name):
            entries_removed.append(name)
            continue
        tech = ", ".join(t for t in (x.strip() for x in _s(p.get("tech"), 300).split(",")) if t and tm.contains_term(chk.norm, t))
        bullets = chk.bullets(p.get("bullets"), 5)
        if name or bullets:
            projects.append({"name": name, "tech": tech, "bullets": bullets})

    education = []
    for ed in raw.get("education") if isinstance(raw.get("education"), list) else []:
        if not isinstance(ed, dict):
            continue
        school = _s(ed.get("school"), 160)
        if school and not chk.appears(school):
            entries_removed.append(school)
            continue
        details = _s(ed.get("details"), 200)
        education.append({
            "degree": _s(ed.get("degree"), 160), "school": school, "dates": _s(ed.get("dates"), 60),
            "details": details if tm.numbers_supported(details, chk.compact) else "",
        })

    certifications = []
    for c in raw.get("certifications") if isinstance(raw.get("certifications"), list) else []:
        c = _s(c, 160)
        if c and chk.appears(c):
            certifications.append(c)
        elif c:
            entries_removed.append(c)

    content = {
        "name": _s(raw.get("name"), 100),
        "contact_line": _s(raw.get("contact_line"), 250),
        "headline": chk.headline_ok(_s(raw.get("headline"), 160), absent),
        "summary": chk.text_ok(_s(raw.get("summary"), 900), absent),
        "skills": skills,
        "experience": experience,
        "projects": projects,
        "education": education,
        "certifications": certifications,
        "achievements": chk.bullets(raw.get("achievements"), 6),
    }
    integrity = {
        "bullets_kept": chk.kept,
        "bullets_removed": len(chk.removed),
        "removed_examples": chk.removed[:3],
        "skills_removed": sorted(set(skills_removed), key=str.lower)[:15],
        "entries_removed": entries_removed[:10],
    }
    return content, integrity


def content_to_text(c: Dict[str, Any]) -> str:
    """Plain text of a tailored resume — for coverage scoring and DOCX/PDF."""
    lines = [c.get("name", ""), c.get("contact_line", ""), c.get("headline", ""), c.get("summary", "")]
    for g in c.get("skills", []):
        lines.append(f"{g['group']}: {', '.join(g['items'])}")
    for e in c.get("experience", []):
        lines.append(f"{e['title']} {e['company']} {e['dates']}")
        lines += [b["text"] for b in e["bullets"]]
    for p in c.get("projects", []):
        lines.append(f"{p['name']} {p['tech']}")
        lines += [b["text"] for b in p["bullets"]]
    for ed in c.get("education", []):
        lines.append(f"{ed['degree']} {ed['school']} {ed['details']}")
    lines += c.get("certifications", [])
    lines += [a["text"] for a in c.get("achievements", [])]
    return "\n".join(x for x in lines if x)


def tailor_resume(inp: ReportInput, keywords: Dict[str, List[str]], attempt_note: str = "") -> Dict[str, Any]:
    all_keywords = keywords.get("must_have", []) + keywords.get("nice_to_have", [])
    prompt = (
        f"TARGET ROLE: {inp.role_title}\nCOMPANY: {inp.company_name or 'not given'}\n"
        f"JOB KEYWORDS (use the ones the candidate genuinely has): {', '.join(all_keywords) or 'n/a'}\n\n"
        f"JOB POSTING:\n{inp.jd}\n\nORIGINAL RESUME:\n{inp.resume}"
    )
    if attempt_note:
        prompt += f"\n\nNOTE: {attempt_note}"
    # The largest generation in the report: under provider rate limits a
    # fallback model sometimes returns malformed JSON (seen live), so one
    # retry before the section is reported as failed.
    content = integrity = None
    for _ in range(2):
        try:
            raw = generate_json(prompt, TAILOR_SYSTEM)
        except Exception as e:
            print(f"[Students tailor] generation failed: {type(e).__name__}: {e}")
            continue
        if not isinstance(raw, dict):
            continue
        content, integrity = validate(raw, inp.resume_text, all_keywords)
        if content["experience"] or content["projects"]:
            break
    if content is None:
        raise ValueError("tailored resume response was not a JSON object")

    # Models sometimes drop Education entirely (seen live). A resume without
    # it is a real defect, so retry once when the original clearly has one.
    if not content["education"] and re.search(r"\beducation\b", inp.resume_text, re.I):
        retry = generate_json(
            prompt + "\n\nIMPORTANT: your previous draft omitted the EDUCATION section. Include every education entry from the original resume.",
            TAILOR_SYSTEM,
        )
        if isinstance(retry, dict):
            retry_content, retry_integrity = validate(retry, inp.resume_text, all_keywords)
            if retry_content["education"] and (retry_content["experience"] or retry_content["projects"]):
                content, integrity = retry_content, retry_integrity
    if not content["experience"] and not content["projects"]:
        raise ValueError("tailored resume had no verifiable experience or projects")
    return {
        "content": content,
        "integrity": integrity,
        "coverage_before": tm.keyword_coverage(inp.resume_text, all_keywords),
        "coverage_after": tm.keyword_coverage(content_to_text(content), all_keywords),
    }
