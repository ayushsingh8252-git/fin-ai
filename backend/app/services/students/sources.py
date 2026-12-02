"""External lookups for the Interview Ready report — Tavily (search with page
text, news) and Apollo (company enrichment only; the free plan blocks people
search, see backend/scripts/apollo_probe.py). Every function returns an
empty result instead of raising, so one dead provider costs a section, not
the whole report. Results are cached for 7 days by the callers."""
from typing import Any, Dict, List, Optional

import requests

from ...config import settings
from ..resilience import CircuitOpenError, call_with_resilience

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
APOLLO_ORG_ENRICH_URL = "https://api.apollo.io/api/v1/organizations/enrich"
MAX_RAW_CHARS = 6000


def _tavily_raw(payload: dict) -> dict:
    resp = requests.post(TAVILY_SEARCH_URL, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def tavily_search_full(
    query: str,
    max_results: int = 5,
    include_raw_content: bool = False,
    topic: str = "general",
    days: Optional[int] = None,
    include_domains: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """[{title, url, content, raw_content?, published_date?}] or [] on any failure."""
    if not settings.TAVILY_API_KEY:
        return []
    payload: Dict[str, Any] = {
        "api_key": settings.TAVILY_API_KEY,
        "query": query,
        "search_depth": "basic",
        "max_results": max_results,
        "include_raw_content": include_raw_content,
        "topic": topic,
    }
    if days:
        payload["days"] = days
    if include_domains:
        payload["include_domains"] = include_domains
    try:
        data = call_with_resilience("tavily", _tavily_raw, payload, max_attempts=2, base_delay=0.3, max_delay=2.0)
    except CircuitOpenError as e:
        print(f"[Students Tavily] circuit open: {e}")
        return []
    except Exception as e:
        print(f"[Students Tavily] search failed: {type(e).__name__}: {e}")
        return []
    out = []
    for r in data.get("results") or []:
        url = (r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        item = {
            "title": (r.get("title") or "").strip()[:200],
            "url": url,
            "content": (r.get("content") or "").strip()[:1200],
        }
        if include_raw_content and r.get("raw_content"):
            item["raw_content"] = r["raw_content"][:MAX_RAW_CHARS]
        if r.get("published_date"):
            item["published_date"] = str(r["published_date"])[:40]
        out.append(item)
    return out


def apollo_org_enrich(domain: str) -> Dict[str, Any]:
    """Company facts from Apollo for a domain, or {} if unavailable."""
    if not settings.APOLLO_API_KEY or not domain:
        return {}
    try:
        resp = requests.get(
            APOLLO_ORG_ENRICH_URL, params={"domain": domain},
            headers={"X-Api-Key": settings.APOLLO_API_KEY, "Cache-Control": "no-cache"}, timeout=20,
        )
        if resp.status_code >= 400:
            print(f"[Students Apollo] enrich HTTP {resp.status_code} for {domain}")
            return {}
        org = resp.json().get("organization") or {}
    except Exception as e:
        print(f"[Students Apollo] enrich failed: {type(e).__name__}: {e}")
        return {}
    if not org:
        return {}
    dept = org.get("departmental_head_count") or {}
    top_departments = sorted(
        ((k.replace("_", " "), v) for k, v in dept.items() if isinstance(v, int) and v > 0),
        key=lambda kv: kv[1], reverse=True,
    )[:6]
    phone = org.get("phone") or (org.get("primary_phone") or {}).get("number")
    return {
        "name": org.get("name"),
        "website": org.get("website_url"),
        "linkedin_url": org.get("linkedin_url"),
        "industry": org.get("industry"),
        "employees": org.get("estimated_num_employees"),
        "founded_year": org.get("founded_year"),
        "hq": ", ".join(p for p in (org.get("city"), org.get("state"), org.get("country")) if p) or None,
        "phone": phone,
        "description": (org.get("short_description") or "")[:1000],
        "technologies": (org.get("technology_names") or [])[:25],
        "departments": [{"name": n, "count": c} for n, c in top_departments],
        "source": "Apollo.io company data",
    }
