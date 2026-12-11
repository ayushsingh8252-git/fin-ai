"""Company policy in hiring prompts (roadmap #24).

The policy corpus a company uploads (the RAG `Rule` table) is the same
shared memory the policy chat answers from. This module pulls the rules that
are about hiring, so the JD generator, decision summary and copilot can
respect them and cite them as "P1", "P2"... Each returned rule carries its
document and page, so a recruiter can check the source.

Nothing here is invented: with no uploaded hiring policy the list is empty
and prompts say so.
"""
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import Document, Rule

HIRING_TERMS = (
    "hiring", "hire", "recruit", "candidate", "interview", "job description", "offer letter", "offer",
    "background check", "background verification", "reference check", "equal opportunity",
    "discriminat", "diversity", "probation", "notice period", "relocation", "salary band",
    "compensation", "referral", "onboard", "applicant",
)


def _search(db: Session, terms: Iterable[str], limit: int) -> List[Rule]:
    clauses = [Rule.canonical_rule.ilike(f"%{t}%") for t in terms if t and t.strip()]
    if not clauses:
        return []
    return (db.query(Rule).filter(or_(*clauses))
            .order_by(Rule.confidence.desc().nullslast()).limit(limit).all())


def hiring_policies(db: Optional[Session] = None, extra_terms: Optional[Iterable[str]] = None,
                    limit: int = 6) -> List[Dict[str, Any]]:
    """Up to `limit` hiring-related rules, most confident first. `extra_terms`
    (e.g. the job title or skills) are matched too, first, so role-specific
    policy wins a slot over generic text."""
    owns = db is None
    if owns:
        from ..database import SessionLocal
        db = SessionLocal()
    try:
        rows: List[Rule] = []
        seen = set()
        extra = [t for t in (extra_terms or []) if t and len(t.strip()) >= 4]
        for r in _search(db, extra, limit) + _search(db, HIRING_TERMS, limit * 2):
            if r.id not in seen and (r.canonical_rule or "").strip():
                seen.add(r.id)
                rows.append(r)
            if len(rows) >= limit:
                break
        doc_names = {}
        doc_ids = {r.document_id for r in rows if r.document_id}
        if doc_ids:
            for d in db.query(Document).filter(Document.id.in_(doc_ids)).all():
                doc_names[d.id] = d.name
        return [{"id": f"P{i}", "rule_id": r.id, "text": (r.canonical_rule or "").strip()[:500], "type": r.type,
                 "document": doc_names.get(r.document_id), "page": r.page}
                for i, r in enumerate(rows, start=1)]
    except Exception as e:
        print(f"[Hiring Policy Warning]: policy lookup failed: {type(e).__name__}: {e}")
        return []
    finally:
        if owns:
            db.close()


def prompt_block(policies: List[Dict[str, Any]]) -> str:
    if not policies:
        return "Company hiring policy: none uploaded. Do not invent any."
    lines = "\n".join(f"{p['id']}: {p['text']}" for p in policies)
    return ("Company hiring policy (follow it; cite the id like P1 when a point depends on it; "
            "do not invent other policy):\n" + lines)
