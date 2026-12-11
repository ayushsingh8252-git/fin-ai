"""Specialist agent roles on the existing planner (roadmap #1).

Instead of one planner that can call every HR tool, a request is handled by a
specialist with a narrow tool set and a short brief:

  screener    resume analysis, matching, screening, assignments
  scheduler   calendar availability and interview invites
  outreach    candidate messages (email / WhatsApp) and their delivery status
  researcher  background checks and company policy questions

A narrower tool set means the planner has fewer wrong tools to pick from,
and a scheduling request can never, for example, place a phone call. The
router is deterministic keyword scoring (no extra LLM call); when no role
clearly wins, the "generalist" role keeps today's full HR tool set.
Every role's tools are a subset of api/agent.py's HR_TOOLS (checked there).
"""
import re
from typing import Dict, FrozenSet, Optional, Tuple

ToolSet = FrozenSet[Tuple[str, str]]

ROLES: Dict[str, Dict] = {
    "screener": {
        "label": "Screening specialist",
        "brief": "You evaluate candidates against job requirements. Prefer analysis tools; do not contact anyone.",
        "tools": frozenset({
            ("hiring", "get_candidate_profile"), ("hiring", "match_candidate_requirement"),
            ("hiring", "get_resume_actionable_summary"), ("hiring", "generate_candidate_assignment"),
            ("screening", "run_screening_analysis"),
        }),
        "keywords": ("resume", "cv", "match", "screen", "score", "skill", "assignment", "assessment", "evaluate",
                     "analy", "fit", "shortlist", "profile"),
    },
    "scheduler": {
        "label": "Scheduling specialist",
        "brief": "You find interview times and create calendar invites. Check availability before booking.",
        "tools": frozenset({
            ("google_calendar", "check_availability"), ("google_calendar", "create_event"),
            ("google_calendar", "create_meet"), ("google_workspace_status", "get_google_integration_status"),
        }),
        "keywords": ("schedule", "calendar", "slot", "availability", "available", "meeting", "meet", "invite",
                     "book", "reschedule", "tomorrow", "next week", "time"),
    },
    "outreach": {
        "label": "Candidate outreach specialist",
        "brief": "You send candidate messages and check whether they were delivered. Keep messages job-related.",
        "tools": frozenset({
            ("gmail", "send_email"), ("whatsapp", "send_whatsapp_message"),
            ("whatsapp", "get_whatsapp_message_status"), ("telephonic", "place_screening_call"),
            ("telephonic", "get_call_status"),
        }),
        "keywords": ("email", "mail", "whatsapp", "message", "send", "call", "phone", "remind", "follow up",
                     "follow-up", "notify", "delivered"),
    },
    "researcher": {
        "label": "Research specialist",
        "brief": "You verify employers and answer company-policy questions from uploaded documents.",
        "tools": frozenset({
            ("background_verification", "verify_company_background"), ("rag", "query_documents"),
        }),
        "keywords": ("policy", "background", "verify", "company", "employer", "document", "handbook",
                     "rule", "allowed", "compliance", "leave"),
    },
}

GENERALIST = "generalist"


def route(prompt: str) -> Tuple[str, Dict[str, int]]:
    """(role, scores). A role must score at least 1 and strictly beat the
    runner-up; otherwise the generalist handles it (multi-domain requests
    such as "screen this resume and email the candidate" need both tool sets)."""
    text = " " + re.sub(r"\s+", " ", (prompt or "").lower()) + " "
    scores = {name: sum(1 for kw in r["keywords"] if kw in text) for name, r in ROLES.items()}
    ordered = sorted(scores.items(), key=lambda kv: -kv[1])
    best, best_score = ordered[0]
    runner_up = ordered[1][1] if len(ordered) > 1 else 0
    if best_score == 0 or best_score == runner_up:
        return GENERALIST, scores
    return best, scores


def tools_for(role: str, all_tools: ToolSet) -> ToolSet:
    if role == GENERALIST or role not in ROLES:
        return all_tools
    return ROLES[role]["tools"] & all_tools


def brief_for(role: str) -> Optional[str]:
    r = ROLES.get(role)
    return r["brief"] if r else None


def catalog(all_tools: ToolSet) -> list:
    out = [{"role": GENERALIST, "label": "Generalist", "tools": sorted(f"{c}.{t}" for c, t in all_tools)}]
    for name, r in ROLES.items():
        out.append({"role": name, "label": r["label"], "brief": r["brief"],
                    "tools": sorted(f"{c}.{t}" for c, t in tools_for(name, all_tools))})
    return out
