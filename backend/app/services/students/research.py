"""Web-researched sections of the Interview Ready report.

C — interview questions: curated from real search results; a question is
    labelled "Seen online" (with its link) only if its words actually match
    the cited source's text, otherwise "AI-predicted".
D — resources for skill gaps: the model may only pick from numbered search
    results, so every link shown came from a real search (no invented URLs).
G — company intelligence: Apollo company facts + the company's own page +
    recent news; each development cites a news link.

All lookups go through store.cached() (7 days; news/openings 3 days).
"""
from datetime import timedelta
from typing import Any, Dict, List, Optional

from ..llm_service import generate_json_resilient as generate_json
from ..web_service import PageFetchError, fetch_public_page
from . import store
from . import text_match as tm
from .review import ReportInput, _str_list
from .sources import apollo_org_enrich, tavily_search_full

SHORT_TTL = timedelta(days=3)
QUESTION_SOURCE_OVERLAP = 0.5
QUESTION_CATEGORIES = ["Behavioral / HR", "Technical", "Role-specific", "Company-specific"]


def _key(*parts: str) -> str:
    return ":".join(tm.normalize(p).replace(" ", "-") for p in parts if p)[:240]


def _idx(value: Any, n: int) -> Optional[int]:
    try:
        i = int(value)
    except (TypeError, ValueError):
        return None
    return i - 1 if 1 <= i <= n else None


# ---- C. interview questions --------------------------------------------------

QUESTIONS_SYSTEM = """You are an interview coach. Using the numbered web SOURCES (interview reports, question lists) plus your knowledge of the role, build the list of questions this candidate is most likely to face.
Return ONLY JSON:
{"questions": [{
  "question": "<the question>",
  "category": "<one of: Behavioral / HR, Technical, Role-specific, Company-specific>",
  "source": <number of the SOURCE where this question (or a very close version) appears, or null if it's your own prediction>,
  "why_they_ask": "<one short sentence>",
  "answer_outline": ["<2-4 bullet points the candidate should cover, using ONLY facts from their resume; where they need their own detail write a [bracketed placeholder]>"]
}]}
Give 15-20 questions across all four categories. Only cite a source if the question really appears there. Company-specific questions need a company; skip that category if none is given."""


def _question_sources(inp: ReportInput) -> List[Dict[str, Any]]:
    role, company = inp.role_title, inp.company_name

    def fetch():
        queries = (
            [f"{company} {role} interview questions", f"{company} interview experience {role}"]
            if company else [f"{role} interview questions and answers", f"{role} interview experience"]
        )
        seen, out = set(), []
        for q in queries:
            for r in tavily_search_full(q, max_results=5, include_raw_content=True):
                if r["url"] not in seen:
                    seen.add(r["url"])
                    out.append(r)
        return out[:7]

    return store.cached(f"iq:{_key(company or '-', role)}", fetch)


def interview_questions(inp: ReportInput) -> Dict[str, Any]:
    sources = _question_sources(inp)
    src_texts = [(s.get("raw_content") or s.get("content") or "")[:3500] for s in sources]
    src_norms = [tm.normalize(t) for t in src_texts]
    numbered = "\n\n".join(f"SOURCE {i + 1}: {s['title']} ({s['url']})\n{t}" for i, (s, t) in enumerate(zip(sources, src_texts)))

    raw = generate_json(
        f"ROLE: {inp.role_title}\nCOMPANY: {inp.company_name or 'not given'}\n\nJOB POSTING:\n{inp.jd[:4000]}\n\n"
        f"CANDIDATE RESUME:\n{inp.resume[:6000]}\n\nSOURCES:\n{numbered or '(no web results found)'}",
        QUESTIONS_SYSTEM,
    )
    items = raw.get("questions") if isinstance(raw, dict) else None
    questions, seen = [], set()
    for q in items if isinstance(items, list) else []:
        if not isinstance(q, dict):
            continue
        text = str(q.get("question") or "").strip()[:400]
        if not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        category = str(q.get("category") or "").strip()
        if category not in QUESTION_CATEGORIES:
            category = "Role-specific"
        if category == "Company-specific" and not inp.company_name:
            category = "Role-specific"
        i = _idx(q.get("source"), len(sources))
        source = None
        if i is not None and tm.token_overlap(text, src_norms[i]) >= QUESTION_SOURCE_OVERLAP:
            source = {"title": sources[i]["title"], "url": sources[i]["url"]}
        questions.append({
            "question": text,
            "category": category,
            "source": source,  # None => AI-predicted
            "why_they_ask": str(q.get("why_they_ask") or "").strip()[:300],
            "answer_outline": _str_list(q.get("answer_outline"), 4, 300),
        })
    return {
        "questions": questions[:20],
        "sources": [{"title": s["title"], "url": s["url"]} for s in sources],
        "seen_online_count": sum(1 for q in questions[:20] if q["source"]),
    }


# ---- D. resources for skill gaps -------------------------------------------

RESOURCES_SYSTEM = """For each skill gap, pick the best learning resources ONLY from that gap's numbered search RESULTS (refer to them by number — you cannot add links). Prefer official docs/certifications, well-known courses and highly-viewed YouTube tutorials.
Return ONLY JSON:
{"gaps": [{
  "skill": "<the skill, exactly as given>",
  "quick_win": <true if a beginner can learn enough to list it honestly in under 1 week>,
  "time_estimate": "<e.g. '3-5 days', '2-3 weeks'>",
  "picks": [{"result": <result number>, "kind": "<course | certification | video | docs | article>", "cost": "<free | paid | free to audit | unknown>", "why": "<one short line>"}],
  "resume_line_after": "<what the candidate could add to their resume AFTER genuinely learning it, with a [placeholder] for their own project/result>"
}]}
At most 2 picks per skill. If no result fits a skill, return an empty picks list for it."""


def learning_resources(inp: ReportInput, missing_must: List[str], missing_nice: List[str]) -> Dict[str, Any]:
    gaps = (missing_must + [k for k in missing_nice if k not in missing_must])[:3]
    if not gaps:
        return {"gaps": [], "note": "Your resume already covers the job's listed skills."}

    results: Dict[str, List[Dict[str, Any]]] = {}
    for skill in gaps:
        results[skill] = store.cached(
            f"res:{_key(skill)}",
            lambda s=skill: tavily_search_full(f"learn {s} free course OR certification OR youtube tutorial", max_results=6),
        )

    blocks = []
    for skill in gaps:
        lines = [f"{i + 1}. {r['title']} — {r['url']}\n   {r['content'][:200]}" for i, r in enumerate(results[skill])]
        blocks.append(f"SKILL GAP: {skill}\nRESULTS:\n" + ("\n".join(lines) or "(none)"))

    raw = generate_json(
        f"TARGET ROLE: {inp.role_title}\n\n" + "\n\n".join(blocks), RESOURCES_SYSTEM,
    )
    by_skill = {}
    for g in (raw.get("gaps") if isinstance(raw, dict) else None) or []:
        if isinstance(g, dict) and g.get("skill"):
            by_skill[str(g["skill"]).strip().lower()] = g

    out = []
    for skill in gaps:
        g = by_skill.get(skill.lower(), {})
        picks = []
        for p in g.get("picks") if isinstance(g.get("picks"), list) else []:
            if not isinstance(p, dict):
                continue
            i = _idx(p.get("result"), len(results[skill]))
            if i is None:
                continue
            r = results[skill][i]
            if any(x["url"] == r["url"] for x in picks):
                continue
            picks.append({
                "title": r["title"], "url": r["url"],
                "kind": str(p.get("kind") or "course").strip()[:20],
                "cost": str(p.get("cost") or "unknown").strip()[:20],
                "why": str(p.get("why") or "").strip()[:200],
            })
        out.append({
            "skill": skill,
            "required": skill in missing_must,
            "quick_win": bool(g.get("quick_win")),
            "time_estimate": str(g.get("time_estimate") or "").strip()[:40],
            "resources": picks[:2],
            "resume_line_after": str(g.get("resume_line_after") or "").strip()[:300],
        })
    return {"gaps": out}


# ---- G. company intelligence -----------------------------------------------

COMPANY_SYSTEM = """Write a short company brief for a job applicant, using ONLY the facts given (company data, the company's own web page, numbered NEWS items). Never guess.
Return ONLY JSON:
{
  "overview": "<2-3 sentences: what the company does and for whom>",
  "products": ["<main product or service>", "... up to 5"],
  "recent_developments": [{"point": "<one-line development>", "news": <NEWS number>}],
  "talking_points": ["<a specific way the candidate can use these facts in their interview or cover note, tied to the role>", "... 3 items"]
}
Only include developments that come from a NEWS item. If no news is given, return an empty list."""


def _openings(company: str, role: str, domain: Optional[str]) -> List[Dict[str, str]]:
    hits = store.cached(
        f"jobs:{_key(company, role)}",
        lambda: tavily_search_full(f"{company} careers {role} job opening", max_results=6),
        ttl=SHORT_TTL,
    )
    name = tm.normalize(company)
    out = []
    for h in hits:
        blob = tm.normalize(f"{h['title']} {h['url']}")
        if name in blob or (domain and domain in h["url"].lower()):
            out.append({"title": h["title"], "url": h["url"]})
    return out[:5]


def company_intel(inp: ReportInput) -> Dict[str, Any]:
    company = inp.company_name.strip()
    domain = tm.domain_of(inp.company_url)
    if not company and not domain:
        return {"available": False, "reason": "Add the company name or website in step 1 to get company insights."}

    facts = store.cached(f"apollo:{domain}", lambda: apollo_org_enrich(domain)) if domain else {}
    company = company or facts.get("name") or domain or ""

    page_text = ""
    if inp.company_url:
        def fetch_page():
            try:
                return fetch_public_page(inp.company_url)["text"][:4000]
            except PageFetchError:
                return ""
        page_text = store.cached(f"page:{domain}", fetch_page) or ""

    news = store.cached(
        f"news:{_key(company)}",
        lambda: tavily_search_full(f"{company} company news", max_results=6, topic="news", days=180),
        ttl=SHORT_TTL,
    )
    company_norm = tm.normalize(company)
    news = [n for n in news if company_norm and company_norm in tm.normalize(f"{n['title']} {n['content']}")][:6]

    numbered_news = "\n".join(
        f"NEWS {i + 1}: {n['title']} ({n.get('published_date', 'date unknown')})\n{n['content'][:400]}" for i, n in enumerate(news)
    )
    facts_text = "\n".join(f"{k}: {v}" for k, v in facts.items() if v and k not in ("source", "departments", "technologies"))
    brief: Dict[str, Any] = {}
    if facts_text or page_text or news:
        try:
            raw = generate_json(
                f"COMPANY: {company}\nROLE APPLIED FOR: {inp.role_title}\n\nCOMPANY DATA:\n{facts_text or '(none)'}\n\n"
                f"COMPANY WEB PAGE:\n{page_text or '(none)'}\n\nNEWS:\n{numbered_news or '(none)'}",
                COMPANY_SYSTEM,
            )
            brief = raw if isinstance(raw, dict) else {}
        except Exception as e:
            print(f"[Students company] brief failed: {type(e).__name__}: {e}")

    developments = []
    for d in brief.get("recent_developments") if isinstance(brief.get("recent_developments"), list) else []:
        if not isinstance(d, dict):
            continue
        i = _idx(d.get("news"), len(news))
        point = str(d.get("point") or "").strip()[:300]
        if i is not None and point:
            developments.append({"point": point, "url": news[i]["url"], "title": news[i]["title"],
                                 "date": news[i].get("published_date")})

    return {
        "available": True,
        "name": company,
        "domain": domain,
        "overview": str(brief.get("overview") or facts.get("description") or "").strip()[:800],
        "products": _str_list(brief.get("products"), 5, 120),
        "facts": {k: facts.get(k) for k in ("industry", "employees", "founded_year", "hq", "phone", "linkedin_url", "website") if facts.get(k)},
        "departments": facts.get("departments", []),
        "technologies": facts.get("technologies", [])[:15],
        "recent_developments": developments[:5],
        "talking_points": _str_list(brief.get("talking_points"), 3, 300),
        "openings": _openings(company, inp.role_title, domain),
        "sources": {
            "company_data": facts.get("source") if facts else None,
            "company_page": inp.company_url or None,
        },
    }
