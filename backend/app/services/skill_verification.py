"""Skill verification (roadmap #17).

Checks each skill the candidate claims (resume) or the job requires against
the independent evidence recorded later:

  * interviews: skills the evaluator saw demonstrated (matched_skills) or
    found missing/weak (missing_skills)
  * assessments: skills the code review saw in the submitted code

Per skill the status is:
  verified      shown in at least one interview or assessment
  contradicted  claimed, but an interview found it missing and nothing showed it
  unverified    no interview or assessment touched it yet
  not_claimed   a job requirement the resume does not list

Deterministic and LLM-free: every status points at the source that set it.
Matching is case- and punctuation-insensitive (e.g. "Node.js" == "nodejs").
"""
import re
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from ..models import Application
from . import candidate_evidence


def _key(skill: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", (skill or "").lower())


def _contains(pool: Dict[str, List[str]], skill: str) -> List[str]:
    k = _key(skill)
    if not k:
        return []
    return [src for src, skills in pool.items() for s in skills
            if _key(s) == k or (len(k) >= 4 and (k in _key(s) or _key(s) in k))]


def verify(ev: Dict[str, Any]) -> Dict[str, Any]:
    shown: Dict[str, List[str]] = {}
    missing: Dict[str, List[str]] = {}
    for i, iv in enumerate(ev["interviews"], start=1):
        src = f"{iv['source']} #{i}"
        shown[src] = iv.get("matched_skills") or []
        missing[src] = iv.get("missing_skills") or []
    for i, a in enumerate(ev["assessments"], start=1):
        shown[f"assessment #{i}"] = a.get("demonstrated_skills") or []

    claimed = list(dict.fromkeys(s.strip() for s in ev["candidate"]["skills"] if s and s.strip()))
    required = list(dict.fromkeys(s.strip() for s in ev["job"]["must_have_skills"] if s and s.strip()))
    claimed_keys = {_key(s) for s in claimed}

    rows = []
    for skill in claimed + [r for r in required if _key(r) not in claimed_keys]:
        is_claimed = _key(skill) in claimed_keys
        evidence_for = sorted(set(_contains(shown, skill)))
        evidence_against = sorted(set(_contains(missing, skill)))
        if evidence_for:
            status = "verified"
        elif not is_claimed:
            status = "not_claimed"
        elif evidence_against:
            status = "contradicted"
        else:
            status = "unverified"
        rows.append({
            "skill": skill, "claimed": is_claimed,
            "required": any(_key(skill) == _key(r) for r in required),
            "status": status, "evidence_for": evidence_for, "evidence_against": evidence_against,
        })

    counts: Dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    required_rows = [r for r in rows if r["required"]]
    return {
        "application_id": ev["application_id"],
        "sources_checked": sorted(shown),
        "has_evidence": bool(shown),
        "counts": counts,
        "required_verified": f"{sum(1 for r in required_rows if r['status'] == 'verified')}/{len(required_rows)}",
        "skills": rows,
    }


def verify_application(db: Session, app: Application) -> Dict[str, Any]:
    return verify(candidate_evidence.collect(db, app))
