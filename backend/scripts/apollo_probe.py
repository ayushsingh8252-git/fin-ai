"""One-off probe: which Apollo.io endpoints does THIS API key's plan allow?

Apollo's free plan gates most of the API, and which endpoints work changes
with the plan, so the Students "HR contacts" feature is built around what this
script reports rather than around Apollo's docs. It prints only HTTP status,
result counts and which fields came back populated — never names, emails or
phone numbers.

Usage (from apps/AI-Policy-Rule-Engine):
    python backend/scripts/apollo_probe.py [company-domain]
Reads APOLLO_API_KEY from the environment or from ./.env.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.apollo.io/api/v1"
HR_TITLES = ["recruiter", "talent acquisition", "human resources", "hr manager"]


def _key() -> str:
    key = os.environ.get("APOLLO_API_KEY", "")
    if not key and os.path.exists(".env"):
        for line in open(".env", encoding="utf-8"):
            if line.startswith("APOLLO_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("APOLLO_API_KEY not set (env or ./.env)")
    return key


def _call(method: str, path: str, key: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}", data=data, method=method,
        headers={"X-Api-Key": key, "Content-Type": "application/json", "Cache-Control": "no-cache"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


def _filled(record: dict, fields: list[str]) -> list[str]:
    return [f for f in fields if record.get(f) not in (None, "", [], {})]


def main() -> None:
    key = _key()
    domain = sys.argv[1] if len(sys.argv) > 1 else "razorpay.com"
    print(f"Probing Apollo with domain={domain}\n")

    status, body = _call("GET", f"/organizations/enrich?domain={domain}", key)
    org = body.get("organization") or {}
    print(f"[organizations/enrich]   HTTP {status}  fields={_filled(org, ['name', 'estimated_num_employees', 'industry', 'linkedin_url', 'phone', 'technology_names', 'short_description', 'departmental_head_count'])}")
    if status >= 400:
        print(f"    error: {str(body)[:200]}")

    person_fields = ["name", "first_name", "last_name", "title", "linkedin_url", "email", "email_status", "phone_numbers", "organization", "has_email", "has_direct_phone"]
    for path in ("/mixed_people/api_search", "/mixed_people/search"):
        status, body = _call("POST", path, key, {
            "q_organization_domains_list": [domain], "person_titles": HR_TITLES, "per_page": 5, "page": 1,
        })
        people = body.get("people") or body.get("contacts") or []
        filled = sorted({f for p in people for f in _filled(p, person_fields)})
        print(f"[{path.strip('/')}]  HTTP {status}  people={len(people)}  total={body.get('total_entries') or (body.get('pagination') or {}).get('total_entries')}  fields={filled}")
        if status >= 400:
            print(f"    error: {str(body)[:200]}")

    # people/match reveals contact data and spends credits on paid plans; the
    # probe only sends a domain + a generic title so no real person is matched
    # on purpose — it just shows whether the endpoint is allowed at all.
    status, body = _call("POST", "/people/match", key, {"domain": domain, "title": "recruiter", "reveal_personal_emails": False})
    print(f"[people/match]           HTTP {status}  allowed={'yes' if status < 400 else 'no'}")
    if status >= 400:
        print(f"    error: {str(body)[:200]}")


if __name__ == "__main__":
    main()
