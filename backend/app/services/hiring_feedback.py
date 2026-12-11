"""Learning from recruiter decisions (roadmap #29).

Every HR stage decision already stores the scores the recruiter saw
(`scores_at_decision`, recruitment_service.transition_stage). This module
reads those decisions back and measures, per job, how well each AI signal
predicted what recruiters actually did:

  * separation (AUC): how often an advanced candidate had a higher score than
    a rejected one. 0.5 = the signal tells you nothing, 1.0 = it separates them
    perfectly.
  * agreement: how often "score >= threshold" matched the human call.
  * overrides: high-scoring candidates rejected and low-scoring ones advanced,
    with the recruiter's reason code, so the gap can be reviewed.

From the AUCs it can SUGGEST ranking weights. It never changes them: the
recruiter applies a suggestion explicitly (PUT /jobs/{id}/ranking-weights).
With too few decisions it says so instead of producing a number.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import CandidateActivity

# Stages that mean "the recruiter moved this person forward".
POSITIVE_STAGES = frozenset({"SHORTLISTED", "INTERVIEW", "SELECTED", "OFFER", "HIRED"})
NEGATIVE_STAGES = frozenset({"REJECTED"})

# scores_at_decision key -> ranking signal it feeds (services/ranking.py).
SIGNAL_KEYS = {"match_score": "resume_match", "interview_score": "interview", "assessment_score": "assessment"}

AGREEMENT_THRESHOLD = 70.0
MIN_DECISIONS = 8          # per signal, before any statistic is reported
MIN_PER_CLASS = 3          # need both advanced and rejected examples
OVERRIDE_HIGH = 75.0
OVERRIDE_LOW = 50.0


def _num(v: Any) -> Optional[float]:
    try:
        return None if v is None or isinstance(v, bool) else float(v)
    except (TypeError, ValueError):
        return None


def decision_records(db: Session, job_id: Optional[str] = None, actor_user_id: Optional[str] = None,
                     days: int = 365) -> List[Dict[str, Any]]:
    """The latest HR decision per application (a later decision replaces an
    earlier one: a re-opened then rejected candidate counts once, as rejected)."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    q = db.query(CandidateActivity).filter(CandidateActivity.actor_type == "hr")
    if job_id:
        q = q.filter(CandidateActivity.job_id == job_id)
    if actor_user_id:
        q = q.filter(CandidateActivity.actor_user_id == actor_user_id)
    latest: Dict[str, Dict[str, Any]] = {}
    for row in q.order_by(CandidateActivity.created_at.asc()).all():
        p = row.payload or {}
        to = p.get("to")
        if to not in POSITIVE_STAGES and to not in NEGATIVE_STAGES:
            continue
        created = row.created_at
        if created is not None and created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if created is not None and created < since:
            continue
        key = row.application_id or row.id
        latest[key] = {
            "application_id": row.application_id,
            "candidate_id": row.candidate_id,
            "job_id": row.job_id,
            "actor_user_id": row.actor_user_id,
            "to": to,
            "advanced": to in POSITIVE_STAGES,
            "reason_code": p.get("reason_code"),
            "scores": p.get("scores_at_decision") or {},
            "decided_at": created.isoformat() if created else None,
        }
    return list(latest.values())


def auc(positives: List[float], negatives: List[float]) -> Optional[float]:
    """Probability a random advanced candidate outscored a random rejected
    one (ties count half). Mann-Whitney U / (n_pos * n_neg)."""
    if not positives or not negatives:
        return None
    wins = 0.0
    for p in positives:
        for n in negatives:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return round(wins / (len(positives) * len(negatives)), 3)


def signal_stats(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for snap_key, signal in SIGNAL_KEYS.items():
        pos = [v for r in records if r["advanced"] and (v := _num(r["scores"].get(snap_key))) is not None]
        neg = [v for r in records if not r["advanced"] and (v := _num(r["scores"].get(snap_key))) is not None]
        n = len(pos) + len(neg)
        entry: Dict[str, Any] = {"signal": signal, "decisions": n, "advanced": len(pos), "rejected": len(neg)}
        if n < MIN_DECISIONS or len(pos) < MIN_PER_CLASS or len(neg) < MIN_PER_CLASS:
            entry.update(status="insufficient_data",
                         reason=f"Needs at least {MIN_DECISIONS} decisions with this score, including "
                                f"{MIN_PER_CLASS} advanced and {MIN_PER_CLASS} rejected.")
            out[signal] = entry
            continue
        agree = sum(1 for v in pos if v >= AGREEMENT_THRESHOLD) + sum(1 for v in neg if v < AGREEMENT_THRESHOLD)
        entry.update(
            status="computed",
            auc=auc(pos, neg),
            agreement_rate=round(agree / n, 3),
            avg_advanced=round(sum(pos) / len(pos), 1),
            avg_rejected=round(sum(neg) / len(neg), 1),
        )
        out[signal] = entry
    return out


def suggest_weights(stats: Dict[str, Dict[str, Any]], current: Dict[str, float]) -> Optional[Dict[str, Any]]:
    """Weight each computed signal by how much better than chance it
    predicted recruiter decisions (AUC - 0.5). Signals without enough data
    keep their current share, so a suggestion never zeroes out a signal just
    because it is rarely available."""
    computed = {s: e for s, e in stats.items() if e.get("status") == "computed"}
    if not computed:
        return None
    lift = {s: max(0.0, e["auc"] - 0.5) for s, e in computed.items()}
    if sum(lift.values()) == 0:
        return {"weights": None, "reason": "No score separated advanced from rejected candidates better than chance."}
    fixed_share = sum(current.get(s, 0.0) for s in current if s not in computed)
    learn_share = max(0.0, 1.0 - fixed_share)
    total_lift = sum(lift.values())
    weights = {s: round(current.get(s, 0.0), 4) for s in current if s not in computed}
    for s, l in lift.items():
        weights[s] = round(learn_share * l / total_lift, 4)
    return {"weights": weights,
            "reason": "Signals that better predicted your team's decisions get more weight. Review before applying."}


def overrides(records: List[Dict[str, Any]], limit: int = 10) -> List[Dict[str, Any]]:
    out = []
    for r in records:
        score = _num(r["scores"].get("match_score"))
        if score is None:
            continue
        if not r["advanced"] and score >= OVERRIDE_HIGH:
            kind = "rejected_despite_high_score"
        elif r["advanced"] and score < OVERRIDE_LOW:
            kind = "advanced_despite_low_score"
        else:
            continue
        out.append({"application_id": r["application_id"], "kind": kind, "match_score": score,
                    "to": r["to"], "reason_code": r["reason_code"], "decided_at": r["decided_at"]})
    return out[:limit]


def reason_breakdown(records: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for r in records:
        if not r["advanced"]:
            code = r["reason_code"] or "unspecified"
            counts[code] = counts.get(code, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def calibration(db: Session, job_id: Optional[str] = None, current_weights: Optional[Dict[str, float]] = None,
                actor_user_id: Optional[str] = None) -> Dict[str, Any]:
    from .ranking import normalize_weights

    records = decision_records(db, job_id=job_id, actor_user_id=actor_user_id)
    stats = signal_stats(records)
    current = normalize_weights(current_weights)
    return {
        "job_id": job_id,
        "decisions": len(records),
        "advanced": sum(1 for r in records if r["advanced"]),
        "rejected": sum(1 for r in records if not r["advanced"]),
        "signals": stats,
        "current_weights": current,
        "suggestion": suggest_weights(stats, current),
        "overrides": overrides(records),
        "reject_reasons": reason_breakdown(records),
    }
