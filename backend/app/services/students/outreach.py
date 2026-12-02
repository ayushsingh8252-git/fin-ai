"""Section E — 3 emails + 3 LinkedIn notes to an HR person / hiring manager.

One generation per report: messages use a {first_name} placeholder that the
page fills with whichever contact the student picks, so switching contacts
never costs another LLM call. Each message gets the same integrity checks as
the tailored resume (no numbers that aren't on the resume, no claiming job
skills the resume lacks); a sentence that fails is removed. Anything left
with stray [brackets] / template junk is dropped rather than shown, so what
the student copies is ready to send.
"""
import re
from typing import Any, Dict, List

from ..llm_service import generate_json_resilient as generate_json
from . import text_match as tm
from .review import ReportInput

LINKEDIN_MAX = 300   # LinkedIn's connection-note limit on most accounts
LINKEDIN_SHORT = 200  # some free accounts get a shorter limit
STYLES = [
    ("direct", "Short & direct", "3-4 sentences. Who you are, the exact role, your single strongest matching proof point, a clear ask."),
    ("value", "Value-first", "Lead with something specific about the company (from COMPANY FACTS if given) and connect it to what you've built. Confident, specific, no flattery."),
    ("advice", "Warm & curious", "Lower-pressure: genuine interest in the team, ask a thoughtful question or for a short chat/advice, mention the role lightly. Friendly, human."),
]

SYSTEM = """You write job-search outreach that busy recruiters and hiring managers actually reply to: specific, short, polite, zero clichés ("I hope this finds you well", "I am writing to express", "passionate", "synergy" are banned).
Write as the CANDIDATE, in first person. Use ONLY facts from the candidate's resume — never invent experience, skills, numbers, scale ("thousands of users") or companies, and keep every achievement attached to the employer or project where the resume says it happened. Address the reader with the literal placeholder {first_name} (it is replaced later). Sign emails with the candidate's real name. No other placeholders or brackets.

Produce exactly 3 emails and 3 LinkedIn notes, one per STYLE below, and make them genuinely different in tone and structure:
STYLES:
1. direct — Short & direct: 3-4 sentences. Who you are, the exact role, your single strongest matching proof point, a clear ask.
2. value — Value-first: lead with something specific about the company (from COMPANY FACTS if given) and connect it to what you've built. Confident, specific, no flattery.
3. advice — Warm & curious: lower-pressure; genuine interest in the team, a thoughtful question or a request for a short chat; mention the role lightly.

Emails: subject line under 9 words; body 70-140 words. LinkedIn notes: under 280 characters each (hard limit), no subject.
Return ONLY JSON:
{"emails": [{"style": "direct|value|advice", "subject": "", "body": ""}], "linkedin": [{"style": "direct|value|advice", "text": ""}]}"""


def _sentences(text: str) -> List[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def _clean(text: str, compact: str, absent: List[str]) -> str:
    """Drop sentences with unsupported numbers or claims of missing skills.
    Greeting/sign-off lines are kept as-is (paragraphs are preserved)."""
    out_paras = []
    for para in (text or "").split("\n"):
        kept = [
            s for s in _sentences(para)
            if tm.numbers_supported(s, compact) and not any(tm.contains_term(tm.normalize(s), k) for k in absent)
        ]
        out_paras.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out_paras)).strip()


def candidate_name(resume_text: str) -> str:
    """The resume's first line when it looks like a name (2-4 words, letters)."""
    for line in (resume_text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        words = line.split()
        if 2 <= len(words) <= 4 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", w) for w in words):
            return line.title() if line.isupper() else line
        return ""
    return ""


_GREETING_RE = re.compile(r"^\s*(hi|hello|dear|hey)\b[^,\n]*,?\s*", re.I)
_SIGNOFF_RE = re.compile(r"\n\s*(best|regards|thanks|thank you|cheers|sincerely|warm regards|best regards)[^\n]*\n?.*$", re.I | re.S)


def frame_email(body: str, name: str) -> str:
    """Always 'Hi {first_name},' + blank line + body + sign-off with the
    candidate's name — models skip these surprisingly often (seen live)."""
    core = _GREETING_RE.sub("", body.strip(), count=1)
    core = _SIGNOFF_RE.sub("", core).strip()
    if name and core.endswith(name):
        core = core[: -len(name)].rstrip(" ,\n-—")
    signoff = f"Best regards,\n{name}" if name else "Best regards"
    return f"Hi {{first_name}},\n\n{core}\n\n{signoff}"


def _ok(text: str) -> bool:
    stripped = text.replace("{first_name}", "")
    return bool(stripped.strip()) and not re.search(r"[\[\]{}<>]|\bINSERT\b|\bTODO\b|lorem", stripped, re.I)


def outreach(inp: ReportInput, keywords: Dict[str, List[str]], company: Dict[str, Any] | None) -> Dict[str, Any]:
    all_kw = (keywords or {}).get("must_have", []) + (keywords or {}).get("nice_to_have", [])
    resume_norm = tm.normalize(inp.resume_text)
    compact = tm.compact(inp.resume_text)
    absent = [k for k in all_kw if not tm.contains_term(resume_norm, k)]

    facts = ""
    if company and company.get("available"):
        bits = [company.get("overview") or ""]
        bits += [d["point"] for d in company.get("recent_developments") or []][:3]
        bits += company.get("products") or []
        facts = "\n".join(f"- {b}" for b in bits if b)

    raw = generate_json(
        f"ROLE: {inp.role_title}\nCOMPANY: {inp.company_name or 'the company'}\n"
        f"JOB KEYWORDS THE CANDIDATE HAS: {', '.join(k for k in all_kw if k not in absent) or 'n/a'}\n"
        f"COMPANY FACTS:\n{facts or '(none)'}\n\nJOB POSTING (excerpt):\n{inp.jd[:2500]}\n\nCANDIDATE RESUME:\n{inp.resume[:6000]}",
        SYSTEM,
    )
    raw = raw if isinstance(raw, dict) else {}
    labels = {k: label for k, label, _ in STYLES}
    sender = candidate_name(inp.resume_text)

    def pick(items: Any, kind: str) -> List[Dict[str, Any]]:
        by_style: Dict[str, Dict[str, Any]] = {}
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict):
                continue
            style = str(it.get("style") or "").strip().lower()
            if style not in labels or style in by_style:
                continue
            if kind == "email":
                subject = _clean(str(it.get("subject") or ""), compact, absent)[:120]
                body = _clean(str(it.get("body") or ""), compact, absent)[:1500]
                if _ok(subject) and _ok(body) and len(body) > 120:
                    body = frame_email(body, sender)
                    by_style[style] = {"style": style, "label": labels[style], "subject": subject, "body": body}
            else:
                text = _clean(str(it.get("text") or ""), compact, absent)
                if _ok(text) and 40 <= len(text) <= LINKEDIN_MAX:
                    by_style[style] = {"style": style, "label": labels[style], "text": text,
                                       "chars": len(text), "fits_short_limit": len(text) <= LINKEDIN_SHORT}
        return [by_style[k] for k, _, _ in STYLES if k in by_style]

    emails = pick(raw.get("emails"), "email")
    notes = pick(raw.get("linkedin"), "linkedin")
    if not emails and not notes:
        raise ValueError("no usable outreach messages were generated")
    return {"emails": emails, "linkedin": notes, "placeholder": "{first_name}"}
