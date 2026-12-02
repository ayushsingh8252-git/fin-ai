import requests
from bs4 import BeautifulSoup
from ..config import settings
from .parsing import text_to_blocks
from .resilience import call_with_resilience, CircuitOpenError

USER_AGENT = "Mozilla/5.0 (compatible; FinAIBot/1.0; +policy-engine)"
MIN_BLOCK_CHARS = 400
TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def _tavily_search_raw(query: str, max_results: int) -> list[dict]:
    resp = requests.post(
        TAVILY_SEARCH_URL,
        json={
            "api_key": settings.TAVILY_API_KEY,
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "content": r.get("content", ""),
        }
        for r in data.get("results", [])
        if r.get("content")
    ]


def tavily_search(query: str, max_results: int = 5) -> list[dict]:
    """
    Live web search via Tavily, used as the assistant's last-resort fallback when
    neither the extracted policy rules nor the indexed document chunks answer the
    question — e.g. general knowledge or anything outside the uploaded documents.
    Returns a list of {title, url, content} results, or [] if no key is configured
    or the request fails (callers treat that the same as "no results").
    Circuit-breaker + retry protected so a Tavily outage fails fast instead of
    stalling every "info missing" answer behind a full timeout.
    """
    if not settings.TAVILY_API_KEY:
        return []
    try:
        return call_with_resilience(
            "tavily", _tavily_search_raw, query, max_results,
            max_attempts=2, base_delay=0.3, max_delay=2.0,
        )
    except CircuitOpenError as e:
        print(f"[Tavily Search Warning]: circuit open, {e}")
        return []
    except Exception as e:
        print(f"[Tavily Search Warning]: {e}")
        return []


def fetch_url_text(url: str) -> dict:
    """Fetches a URL and extracts a clean readable title + body text."""
    resp = call_with_resilience(
        "web_crawl", requests.get, url, headers={"User-Agent": USER_AGENT}, timeout=20,
        max_attempts=2, base_delay=0.3, max_delay=2.0,
    )
    resp.raise_for_status()

    content_type = resp.headers.get("content-type", "")
    if "html" not in content_type and "text" not in content_type:
        raise ValueError(f"Unsupported content type for crawling: {content_type or 'unknown'}")

    return _html_to_text(resp.text, url)


def _html_to_text(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg", "form", "iframe"]):
        tag.decompose()

    title = soup.title.string.strip() if soup.title and soup.title.string else url

    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text(separator="\n")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    cleaned = "\n".join(lines)

    if not cleaned:
        raise ValueError("No readable text content found at this URL.")

    return {"title": title, "text": cleaned}


def crawl_url_to_blocks(url: str) -> tuple[list[dict], str]:
    """
    Crawls a URL and converts its text into block dicts shaped like parse_pdf()'s
    output (page/text/bbox/page_dim), so it can flow through the same
    chunk_document() -> rule-extraction pipeline used for PDF uploads.
    """
    data = fetch_url_text(url)
    return text_to_blocks(data["text"], MIN_BLOCK_CHARS), data["title"]


# ---------------------------------------------------------------------------
# Public-page fetching for the sign-in-free Students page.
#
# fetch_url_text() above is only reachable by signed-in users (policy upload).
# The Students page lets ANY visitor submit a URL, so a plain requests.get()
# would let them make this server fetch internal addresses (Redis/Postgres on
# the Docker network, the EC2 metadata endpoint at 169.254.169.254, ...).
# fetch_public_page() resolves the host and refuses anything that isn't a
# public IP, re-checks every redirect hop itself, and caps the body size.
# When a page can't be read directly (bot-blocked job boards, JS-only sites
# that return an empty shell) it falls back to Tavily Extract, which fetches
# on Tavily's side — never on ours.
# ---------------------------------------------------------------------------
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"
MAX_PUBLIC_FETCH_BYTES = 3_000_000
MAX_REDIRECTS = 4
MIN_USEFUL_PAGE_CHARS = 300


class PageFetchError(ValueError):
    """Message is safe to show to the visitor."""


def assert_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise PageFetchError("Only http:// or https:// links are supported.")
    if parsed.port not in (None, 80, 443):
        raise PageFetchError("That link uses a non-standard port, which isn't supported.")
    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror:
        raise PageFetchError("Couldn't find that website — check the link.")
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        if not ip.is_global:
            raise PageFetchError("That link doesn't point to a public website.")


def _fetch_public_direct(url: str) -> dict:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        assert_public_url(current)
        resp = requests.get(
            current, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain"},
            timeout=15, allow_redirects=False, stream=True,
        )
        if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("location")
            resp.close()
            if not location:
                break
            current = urljoin(current, location)
            continue
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if "html" not in content_type and "text" not in content_type:
            resp.close()
            raise PageFetchError("That link isn't a web page (it may be a file or image).")
        body = b""
        for chunk in resp.iter_content(64_000):
            body += chunk
            if len(body) > MAX_PUBLIC_FETCH_BYTES:
                break
        resp.close()
        html = body.decode(resp.encoding or "utf-8", errors="replace")
        return _html_to_text(html, current)
    raise PageFetchError("That link redirects too many times.")


def tavily_extract(url: str) -> dict | None:
    """Tavily Extract (same API key as search). Returns {title, text} or None."""
    if not settings.TAVILY_API_KEY:
        return None
    try:
        resp = requests.post(
            TAVILY_EXTRACT_URL,
            json={"api_key": settings.TAVILY_API_KEY, "urls": [url], "extract_depth": "basic"},
            timeout=30,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
        if results and (results[0].get("raw_content") or "").strip():
            return {"title": results[0].get("title") or url, "text": results[0]["raw_content"].strip()}
    except Exception as e:
        print(f"[Tavily Extract Warning]: {type(e).__name__}: {e}")
    return None


def fetch_public_page(url: str, min_chars: int = MIN_USEFUL_PAGE_CHARS) -> dict:
    """Readable text of a visitor-supplied public URL: direct fetch first,
    Tavily Extract if that fails or returns an empty JS shell. Returns
    {title, text, url, method: "direct" | "tavily_extract"}; raises
    PageFetchError (visitor-safe message) if neither worked."""
    url = (url or "").strip()
    if url and "://" not in url:
        url = f"https://{url}"
    assert_public_url(url)  # bad links fail fast, before spending a Tavily credit

    direct_error = None
    try:
        page = _fetch_public_direct(url)
        if len(page["text"]) >= min_chars:
            return {**page, "url": url, "method": "direct"}
    except PageFetchError as e:
        if "public website" in str(e) or "isn't a web page" in str(e):
            raise
        direct_error = e
    except Exception as e:
        direct_error = e

    extracted = tavily_extract(url)
    if extracted and len(extracted["text"]) >= min_chars:
        return {**extracted, "url": url, "method": "tavily_extract"}

    if direct_error:
        print(f"[Public Fetch] direct fetch failed for {urlparse(url).hostname}: {type(direct_error).__name__}")
    raise PageFetchError(
        "Couldn't read that page (the site may block automated access). Paste the text instead."
    )
