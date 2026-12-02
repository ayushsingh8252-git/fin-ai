"""Section B — HR / hiring contacts for the target company.

What's possible on the current API keys (see scripts/apollo_probe.py):
Apollo's free plan gives company data only, no people or emails. So:

- PEOPLE come from Tavily `site:linkedin.com/in` searches. Only real LinkedIn
  profile URLs that appeared in results are shown; nothing is invented.
- CONFIDENCE is rule-based, never model-judged:
    High   — the profile's own headline names the company AND an HR /
             recruiting / hiring-manager role
    Medium — one of those is in the headline, the other only in the snippet
    Low    — weaker matches (company only mentioned in passing)
  Results whose text never mentions the company at all are dropped.
  "Found in search" ≠ "currently works there" — profiles can be stale, and
  the UI says so.
- EMAILS are never claimed as verified (no paid verifier on this plan):
    * published company addresses (careers@, hr@…) found on public pages are
      shown with their source link;
    * a personal address is a GUESS built from the company's email pattern —
      inferred from addresses seen on public pages when possible — and the
      domain's MX record is checked so "this domain receives mail" is a fact.
- PHONE: only a company / HR-desk number (Apollo or public web). Personal
  numbers are never looked up or shown.
"""
import re
from typing import Any, Dict, List, Optional, Tuple

from ...agent_tools.verification_tools import _parse_name_and_title
from . import store
from . import text_match as tm
from .review import ReportInput
from .sources import apollo_org_enrich, tavily_search_full

HM_TITLES = ("engineering manager", "hiring manager", "head of engineering", "team lead", "tech lead",
             "director of engineering", "vp engineering", "cto", "head of product", "product manager")
GENERIC_LOCALPARTS = ("careers", "career", "jobs", "job", "hr", "hiring", "talent", "recruit", "recruitment",
                      "recruiting", "people", "humanresources", "campus", "internship", "contact", "hello", "info")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PATTERNS = {
    "first.last": lambda f, l: f"{f}.{l}",
    "first": lambda f, l: f,
    "flast": lambda f, l: f"{f[:1]}{l}",
    "firstlast": lambda f, l: f"{f}{l}",
    "first_last": lambda f, l: f"{f}_{l}",
    "firstl": lambda f, l: f"{f}{l[:1]}",
}


def _clean_name(name: str) -> Tuple[str, str]:
    """('Priya', 'Sharma') from 'Priya Sharma, PHR' — ASCII letters only, for email guessing."""
    name = re.sub(r"\(.*?\)|,.*$", "", name or "").strip()
    parts = [re.sub(r"[^a-z]", "", p.lower()) for p in name.split()]
    parts = [p for p in parts if p and p not in ("mr", "ms", "mrs", "dr")]
    if not parts:
        return "", ""
    return parts[0], (parts[-1] if len(parts) > 1 else "")


# Whole-word matching on purpose: verification_tools._score_title does a
# plain substring test, so "hr" matches "through" or "Shree".
_HR_RE = re.compile(
    r"\b(hr|hrbp|chro|human resources?|recruit\w*|talent acquisition|talent partner|people operations|"
    r"people partner|head of people|campus hiring|hiring partner|staffing)\b", re.I)
_HM_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in HM_TITLES) + r")\b", re.I)


def _role_kind(text: str) -> Optional[str]:
    if _HR_RE.search(text or ""):
        return "hr"
    if _HM_RE.search(text or ""):
        return "hiring_manager"
    return None


def _search_people(company: str, role: str) -> List[Dict[str, Any]]:
    queries = [
        f'site:linkedin.com/in "{company}" ("talent acquisition" OR recruiter OR "HR manager" OR "human resources")',
        f'site:linkedin.com/in "{company}" ("HR business partner" OR "people operations" OR "campus hiring" OR "technical recruiter")',
        f'site:linkedin.com/in "{company}" ("engineering manager" OR "hiring manager" OR "tech lead") {role}',
    ]
    seen, out = set(), []
    for q in queries:
        for r in tavily_search_full(q, max_results=8):
            url = r["url"].split("?")[0].rstrip("/")
            if "linkedin.com/in/" not in url.lower() or url in seen:
                continue
            seen.add(url)
            out.append({**r, "url": url})
    return out


def score_contact(hit: Dict[str, Any], company: str) -> Optional[Dict[str, Any]]:
    headline = hit.get("title") or ""
    snippet = hit.get("content") or ""
    company_norm = tm.normalize(company)
    in_head = bool(company_norm) and company_norm in tm.normalize(headline)
    in_snip = bool(company_norm) and company_norm in tm.normalize(snippet)
    if not (in_head or in_snip):
        return None  # never mentions the company: not a contact for it
    kind_head = _role_kind(headline)
    kind_any = kind_head or _role_kind(snippet)
    if not kind_any:
        return None
    if in_head and kind_head:
        confidence = "high"
    elif (in_head and kind_any) or (in_snip and kind_head):
        confidence = "medium"
    else:
        confidence = "low"
    name, title = _parse_name_and_title(headline)
    if not name or name.lower().startswith(("linkedin", "http")):
        return None
    return {
        "name": name[:80],
        "title": (title or "")[:140],
        "kind": kind_any,  # "hr" | "hiring_manager"
        "linkedin_url": hit["url"],
        "confidence": confidence,
        "evidence": snippet[:220],
    }


def _published_emails(domain: str) -> Tuple[List[Dict[str, str]], Optional[str]]:
    """(published generic addresses with sources, inferred personal pattern)."""
    hits = tavily_search_full(f'"@{domain}" email careers OR hr OR jobs OR contact', max_results=8)
    published: Dict[str, Dict[str, str]] = {}
    pattern_votes: Dict[str, int] = {}
    for h in hits:
        for email in EMAIL_RE.findall(f"{h.get('content', '')} {h.get('title', '')}"):
            email = email.lower().strip(".")
            local, _, dom = email.partition("@")
            if dom != domain and not dom.endswith("." + domain):
                continue
            if any(local.startswith(g) for g in GENERIC_LOCALPARTS):
                published.setdefault(email, {"email": email, "source_url": h["url"], "source_title": h["title"]})
            elif re.fullmatch(r"[a-z]+\.[a-z]+", local):
                pattern_votes["first.last"] = pattern_votes.get("first.last", 0) + 1
            elif re.fullmatch(r"[a-z]+_[a-z]+", local):
                pattern_votes["first_last"] = pattern_votes.get("first_last", 0) + 1
    # Personal-looking addresses are only used to learn the pattern — never shown.
    pattern = max(pattern_votes, key=pattern_votes.get) if pattern_votes else None
    return list(published.values())[:5], pattern


def domain_accepts_mail(domain: str) -> Optional[bool]:
    try:
        import dns.resolver
        answers = dns.resolver.resolve(domain, "MX", lifetime=5)
        return len(answers) > 0
    except Exception as e:
        name = type(e).__name__
        if name in ("NXDOMAIN", "NoAnswer", "NoNameservers"):
            return False
        return None  # timeout / resolver trouble — unknown, not "no"


def guess_emails(name: str, domain: str, pattern: Optional[str]) -> Optional[Dict[str, Any]]:
    first, last = _clean_name(name)
    if not first or not domain:
        return None
    order = [pattern] if pattern in PATTERNS else []
    order += [p for p in ("first.last", "first", "flast", "firstlast") if p not in order]
    candidates = []
    for p in order:
        if not last and p != "first":
            continue
        local = PATTERNS[p](first, last)
        if local and f"{local}@{domain}" not in candidates:
            candidates.append(f"{local}@{domain}")
    if not candidates:
        return None
    return {
        "best_guess": candidates[0],
        "alternatives": candidates[1:3],
        "status": "guessed",
        "basis": f"company pattern {pattern} seen on public pages" if pattern else "common pattern — not confirmed for this company",
    }


def hr_contacts(inp: ReportInput) -> Dict[str, Any]:
    company = inp.company_name.strip()
    domain = tm.domain_of(inp.company_url)
    if not company and not domain:
        return {"available": False, "reason": "Add the company name or website in step 1 to find HR contacts."}

    facts = store.cached(f"apollo:{domain}", lambda: apollo_org_enrich(domain)) if domain else {}
    company = company or facts.get("name") or ""
    domain = domain or tm.domain_of(facts.get("website"))

    hits = store.cached(f"people:{tm.normalize(company)}:{tm.normalize(inp.role_title)}"[:240],
                        lambda: _search_people(company, inp.role_title))
    contacts = []
    for h in hits:
        c = score_contact(h, company)
        if c:
            contacts.append(c)
    rank = {"high": 0, "medium": 1, "low": 2}
    contacts.sort(key=lambda c: (rank[c["confidence"]], 0 if c["kind"] == "hr" else 1))
    contacts = contacts[:10]

    published, pattern = ([], None)
    mx = None
    if domain:
        published, pattern = store.cached(f"emails:{domain}", lambda: list(_published_emails(domain)), cache_empty=True) or ([], None)
        mx = domain_accepts_mail(domain)
    for c in contacts:
        c["email"] = guess_emails(c["name"], domain, pattern) if domain and mx is not False else None

    return {
        "available": True,
        "company": company,
        "domain": domain,
        "domain_accepts_mail": mx,
        "company_phone": facts.get("phone"),
        "company_linkedin": facts.get("linkedin_url"),
        "published_emails": published,
        "contacts": contacts,
        "notes": [
            "People are from public LinkedIn search results — check the profile before reaching out; job titles can be out of date.",
            "Emails marked 'Guessed' are not verified. Prefer a LinkedIn message, or send to a published company address.",
        ],
    }
