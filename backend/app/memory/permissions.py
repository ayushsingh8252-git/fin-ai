"""Per-agent memory permissions (roadmap #38).

Every agent reads candidate memory through memory.orchestrator, so the rules
for "which agent may see what" live here, in one table, instead of being
trusted to each caller:

  tiers         which memory tiers the agent may read at all
  episodes_from whose past sessions it may see ("*" = every agent)
  transcripts   whether it may see full transcripts, not just summaries

An agent type not listed gets nothing (least privilege): a new agent has to
be added here on purpose before it can read anyone's history.
"""
from typing import Any, Dict, FrozenSet, Optional, Union

ALL_TIERS = frozenset({"global", "episodic", "semantic", "graph"})

POLICY: Dict[str, Dict[str, Any]] = {
    # HR-facing assistant: a signed-in recruiter already sees all of this in the UI.
    "recruiter_copilot": {"tiers": ALL_TIERS, "episodes_from": "*", "transcripts": True},
    # Interviewers: earlier interview/phone-screen summaries help avoid repeating
    # questions; they never read raw transcripts or other agents' data.
    "screening": {"tiers": ALL_TIERS, "episodes_from": frozenset({"screening", "telephonic"}), "transcripts": False},
    "telephonic": {"tiers": ALL_TIERS, "episodes_from": frozenset({"screening", "telephonic"}), "transcripts": False},
    "whatsapp": {"tiers": frozenset({"global", "episodic"}),
                 "episodes_from": frozenset({"screening", "telephonic", "whatsapp"}), "transcripts": False},
    # Fraud checks documents; what a candidate said in an interview is not its business.
    "fraud": {"tiers": frozenset({"global", "graph"}), "episodes_from": frozenset(), "transcripts": False},
    # Policy chat answers from company policy only.
    "rag": {"tiers": frozenset({"global"}), "episodes_from": frozenset(), "transcripts": False},
    # The open students demo must never see HR candidate memory.
    "student": {"tiers": frozenset(), "episodes_from": frozenset(), "transcripts": False},
}

_NOTHING = {"tiers": frozenset(), "episodes_from": frozenset(), "transcripts": False}


def policy_for(agent_type: Optional[str]) -> Dict[str, Any]:
    return POLICY.get((agent_type or "").strip().lower(), _NOTHING)


def can_read_tier(agent_type: Optional[str], tier: str) -> bool:
    return tier in policy_for(agent_type)["tiers"]


def can_see_episode(agent_type: Optional[str], episode_agent: Optional[str]) -> bool:
    allowed: Union[str, FrozenSet[str]] = policy_for(agent_type)["episodes_from"]
    return allowed == "*" or (episode_agent or "") in allowed


def filter_context(agent_type: Optional[str], context: Dict[str, Any]) -> Dict[str, Any]:
    """Applies the policy to a get_context_for() bundle. Removed tiers become
    None (not []), so a caller can tell "not permitted" from "nothing stored"."""
    pol = policy_for(agent_type)
    out = dict(context)
    for tier in ALL_TIERS:
        if tier not in pol["tiers"]:
            out[tier] = None
    if out.get("episodic") is not None:
        eps = [e for e in out["episodic"] if can_see_episode(agent_type, e.get("agent_type"))]
        if not pol["transcripts"]:
            eps = [{k: v for k, v in e.items() if k != "transcript"} for e in eps]
        out["episodic"] = eps
    if out.get("semantic") is not None:
        out["semantic"] = [f for f in out["semantic"] if can_see_episode(agent_type, f.get("agent_type"))]
    out["permissions"] = {"agent_type": agent_type, "tiers": sorted(pol["tiers"]),
                          "transcripts": pol["transcripts"]}
    return out
