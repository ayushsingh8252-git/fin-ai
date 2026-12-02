"""JD keywords + Section F (resume review).

The fit verdict and pros/cons are LLM-written, but every quote is checked
against the resume (dropped if it isn't really there), and the ATS-style
score is computed here from keyword coverage and format checks — never
asked of the model."""
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ..llm_service import generate_json_resilient as generate_json
from . import text_match as tm

MAX_RESUME_CHARS = 12000
MAX_JD_CHARS = 8000


@dataclass
class ReportInput:
    role_title: str
    jd_text: str
    resume_text: str
    company_name: str = ""
    company_url: str = ""

    @property
    def resume(self) -> str:
        return self.resume_text[:MAX_RESUME_CHARS]

    @property
    def jd(self) -> str:
        return self.jd_text[:MAX_JD_CHARS]


def _str_list(value: Any, limit: int, max_len: int = 300) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out, seen = [], set()
    for v in value:
        s = str(v or "").strip()[:max_len]
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out[:limit]


def _score(value: Any) -> Optional[int]:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return None


# ---- JD keywords --------------------------------------------------------------

KEYWORDS_SYSTEM = """Extract the skills, tools, technologies and qualifications a job posting asks for. Use ONLY what the posting says.
Return ONLY JSON: {"must_have": ["<short keyword, 1-3 words, e.g. Python, REST API, Docker, B.Tech>"], "nice_to_have": ["..."]}
must_have = required / "must" / core responsibilities; nice_to_have = "preferred", "plus", "bonus". At most 15 must_have and 10 nice_to_have. Short keywords only — no sentences, no soft-skill fluff like "team player" unless the posting stresses it."""


def jd_keywords(inp: ReportInput) -> Dict[str, List[str]]:
    try:
        raw = generate_json(f"ROLE: {inp.role_title}\n\nJOB POSTING:\n{inp.jd}", KEYWORDS_SYSTEM)
    except Exception as e:
        print(f"[Students keywords] failed: {type(e).__name__}: {e}")
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    must = _str_list(raw.get("must_have"), 15, 40)
    nice = [k for k in _str_list(raw.get("nice_to_have"), 10, 40) if k.lower() not in {m.lower() for m in must}]
    return {"must_have": must, "nice_to_have": nice}


# ---- deterministic ATS-style checks ------------------------------------------

_SECTION_PATTERNS = {
    "Experience": r"\b(experience|employment|work history|internships?)\b",
    "Education": r"\beducation\b",
    "Skills": r"\b(skills|technical skills|tech stack)\b",
    "Projects": r"\bprojects?\b",
}


def ats_checks(resume_text: str) -> List[Dict[str, Any]]:
    text = resume_text or ""
    lower = text.lower()
    words = len(re.findall(r"\w+", text))
    quantified = len(tm.numbers_in(text))
    checks = [
        {"label": "Email address", "ok": bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text))},
        {"label": "Phone number", "ok": bool(re.search(r"(\+?\d[\d\s().-]{8,}\d)", text))},
        {"label": "LinkedIn or GitHub link", "ok": "linkedin" in lower or "github" in lower},
    ]
    for name, pat in _SECTION_PATTERNS.items():
        checks.append({"label": f"{name} section", "ok": bool(re.search(pat, lower))})
    checks.append({
        "label": "Length (250–1,000 words)", "ok": 250 <= words <= 1000,
        "detail": f"{words} words",
    })
    checks.append({
        "label": "Quantified results (numbers, %)", "ok": quantified >= 3,
        "detail": f"{quantified} found",
    })
    return checks


def ats_score(must_pct: Optional[int], nice_pct: Optional[int], checks: List[Dict[str, Any]]) -> Optional[int]:
    if must_pct is None and nice_pct is None:
        return None
    format_pct = 100 * sum(1 for c in checks if c["ok"]) / len(checks) if checks else 0
    must = must_pct if must_pct is not None else (nice_pct or 0)
    nice = nice_pct if nice_pct is not None else must
    return round(0.6 * must + 0.15 * nice + 0.25 * format_pct)


# ---- Section F ---------------------------------------------------------------

REVIEW_SYSTEM = """You are a strict, fair resume reviewer. Compare the candidate's resume with the job below. Judge ONLY what the resume says. Every quote MUST be copied word-for-word from the resume (a short exact phrase); if you can't quote it, leave "quote" empty.
Return ONLY JSON:
{
  "fit_score": <0-100: how well this resume matches THIS job>,
  "fit_reasons": ["<short reason>", "... 2-4 items"],
  "summary": "<2 sentences: overall verdict for this job>",
  "pros": [{"point": "<a strength for this job>", "quote": "<exact resume phrase>"}],
  "cons": [{"point": "<a weakness or gap for this job>", "quote": "<exact resume phrase, or empty if it's something missing>", "fix": "<specific fix>"}],
  "red_flags": [{"issue": "<e.g. unexplained gap, no measurable results, typos, vague bullets>", "quote": "<exact phrase or empty>"}],
  "top_actions": ["<the 3 highest-impact changes to make before applying>"]
}
3-6 pros, 3-6 cons, 0-4 red_flags, exactly 3 top_actions."""


def resume_review(inp: ReportInput, keywords: Dict[str, List[str]]) -> Dict[str, Any]:
    resume_norm = tm.normalize(inp.resume)
    must_cov = tm.keyword_coverage(inp.resume, keywords.get("must_have", []))
    nice_cov = tm.keyword_coverage(inp.resume, keywords.get("nice_to_have", []))
    checks = ats_checks(inp.resume_text)

    raw = generate_json(
        f"ROLE: {inp.role_title}\nCOMPANY: {inp.company_name or 'not given'}\n\nJOB POSTING:\n{inp.jd}\n\nRESUME:\n{inp.resume}",
        REVIEW_SYSTEM,
    )
    raw = raw if isinstance(raw, dict) else {}

    def quoted(items: Any, keys: List[str], limit: int) -> List[Dict[str, Any]]:
        out = []
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict):
                continue
            entry = {k: str(it.get(k) or "").strip()[:400] for k in keys}
            if not entry.get(keys[0]):
                continue
            q = str(it.get("quote") or "").strip()[:300]
            entry["quote"] = q if q and tm.quote_in_text(q, resume_norm) else ""
            out.append(entry)
        return out[:limit]

    return {
        "fit_score": _score(raw.get("fit_score")),
        "fit_reasons": _str_list(raw.get("fit_reasons"), 4),
        "summary": str(raw.get("summary") or "").strip()[:600],
        "pros": quoted(raw.get("pros"), ["point"], 6),
        "cons": quoted(raw.get("cons"), ["point", "fix"], 6),
        "red_flags": quoted(raw.get("red_flags"), ["issue"], 4),
        "top_actions": _str_list(raw.get("top_actions"), 3),
        "keywords": {"must_have": must_cov, "nice_to_have": nice_cov},
        "ats_checks": checks,
        "ats_score": ats_score(must_cov["percent"], nice_cov["percent"], checks),
    }
