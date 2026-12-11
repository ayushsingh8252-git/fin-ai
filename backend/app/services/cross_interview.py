"""Cross-interview context: consistency across resume, phone screen and
interviews (roadmap #25).

Two layers:
  1. Deterministic checks that need no AI: a skill the resume claims that an
     interview found missing, and a resume experience figure that disagrees
     with the experience the candidate states in a transcript
     ("I have 3 years of experience").
  2. An LLM pass over the resume facts and the transcripts that must quote
     both sides of every inconsistency it reports. Findings without both
     quotes are dropped.

Needs at least two sources (resume + one conversation); otherwise it
reports insufficient evidence instead of guessing. The result is a prompt
for a human to ask about, never a verdict on honesty.
"""
import re
from typing import Any, Dict, List, Optional

from .llm_service import generate_json_resilient as generate_json
from .skill_verification import _key

CONSISTENCY_SYSTEM_INSTRUCTION = """You compare what a job candidate said in different hiring stages.
You get the resume facts and transcripts from phone screens and interviews.
Report ONLY genuine factual inconsistencies (dates, years of experience, employers, job titles, project ownership, skills claimed vs. admitted).
Do NOT report differences in wording, more detail in one place, or nervousness.
Every finding MUST quote the exact text from both sources; if you cannot quote both, do not report it.
Return ONLY a JSON object:
{"findings": [{"topic": "<short topic>", "source_a": "<resume|phone screen|interview #n>", "quote_a": "<exact quote>",
  "source_b": "<...>", "quote_b": "<exact quote>", "severity": "<low|medium|high>",
  "suggested_question": "<a neutral follow-up question a recruiter could ask>"}],
 "consistent_points": ["<a fact that was consistent across sources>", "..."]}
At most 6 findings and 4 consistent points. An empty findings list is a fine answer."""

_YEARS_SAID = re.compile(r"\b(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp\b|working|in the industry)", re.I)


def _candidate_text(transcript: List[Dict[str, Any]]) -> str:
    return " ".join(str(t.get("text") or "") for t in transcript if t.get("role") in ("candidate", "user"))


def deterministic_checks(ev: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = []
    claimed = {_key(s): s for s in ev["candidate"]["skills"] if s}
    for i, iv in enumerate(ev["interviews"], start=1):
        src = f"{iv['source']} #{i}"
        for m in iv.get("missing_skills") or []:
            if _key(m) in claimed:
                findings.append({
                    "topic": f"Skill: {claimed[_key(m)]}", "source_a": "resume", "quote_a": f"Lists {claimed[_key(m)]} as a skill",
                    "source_b": src, "quote_b": f"Evaluator marked {m} as missing or weak", "severity": "medium",
                    "suggested_question": f"Can you walk me through a recent piece of work where you used {claimed[_key(m)]}?",
                    "method": "rule",
                })
        years_resume = ev["candidate"].get("experience_years")
        said = _YEARS_SAID.findall(_candidate_text(iv.get("transcript") or []))
        if years_resume is not None and said:
            stated = max(float(x) for x in said)
            if abs(stated - float(years_resume)) >= 2:
                findings.append({
                    "topic": "Years of experience", "source_a": "resume", "quote_a": f"{years_resume} years",
                    "source_b": src, "quote_b": f"Candidate said {stated:g} years", "severity": "medium",
                    "suggested_question": "Could you clarify your total years of professional experience and how you count them?",
                    "method": "rule",
                })
    return findings


def _resume_facts(ev: Dict[str, Any]) -> str:
    c = ev["candidate"]
    lines = [f"Skills: {', '.join(c['skills'][:30])}" if c["skills"] else "",
             f"Experience: {c.get('experience_text') or c.get('experience_years') or 'not stated'}"]
    for w in (c.get("work_history") or [])[:8]:
        lines.append(f"- {w.get('title') or '?'} at {w.get('company') or '?'} ({w.get('start') or '?'} to {'present' if w.get('is_current') else w.get('end') or '?'})")
    if c.get("summary"):
        lines.append(f"Summary: {c['summary'][:600]}")
    return "\n".join(l for l in lines if l)


def check(ev: Dict[str, Any]) -> Dict[str, Any]:
    conversations = [iv for iv in ev["interviews"] if iv.get("transcript")]
    base = {"application_id": ev["application_id"], "sources": ["resume"] + [f"{iv['source']} #{i}" for i, iv in enumerate(ev["interviews"], 1)]}
    rule_findings = deterministic_checks(ev)
    if not conversations:
        return {**base, "status": "insufficient_evidence" if not rule_findings else "rules_only",
                "message": "Needs at least one finished phone screen or interview transcript to compare with the resume.",
                "findings": rule_findings, "consistent_points": []}

    parts = [f"RESUME:\n{_resume_facts(ev)}"]
    for i, iv in enumerate(ev["interviews"], start=1):
        if iv.get("transcript"):
            text = "\n".join(f"{t.get('role')}: {t.get('text')}" for t in iv["transcript"])[:6000]
            parts.append(f"{iv['source'].upper()} #{i} TRANSCRIPT:\n{text}")
    llm_findings: List[Dict[str, Any]] = []
    consistent: List[str] = []
    status = "checked"
    try:
        r = generate_json("\n\n".join(parts), CONSISTENCY_SYSTEM_INSTRUCTION)
        for f in (r.get("findings") if isinstance(r, dict) else None) or []:
            if isinstance(f, dict) and str(f.get("quote_a") or "").strip() and str(f.get("quote_b") or "").strip():
                llm_findings.append({k: str(f.get(k) or "")[:400] for k in
                                     ("topic", "source_a", "quote_a", "source_b", "quote_b", "severity", "suggested_question")}
                                    | {"method": "ai"})
        consistent = [str(x)[:300] for x in ((r.get("consistent_points") if isinstance(r, dict) else None) or [])][:4]
    except Exception as e:
        status = "rules_only"
        consistent = []
        llm_findings = []
        base["message"] = f"AI comparison unavailable ({type(e).__name__}); showing rule-based checks only."
    return {**base, "status": status, "findings": (rule_findings + llm_findings)[:10], "consistent_points": consistent}
