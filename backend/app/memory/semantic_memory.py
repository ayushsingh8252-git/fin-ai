"""Semantic/long-term memory — durable facts ("candidate has 5 years Python",
"role requires VP approval for remote work") stored as embeddings in Pinecone
so any agent can retrieve them by meaning, not just by exact session/subject
id lookup (that's episodic memory's job).

Reuses the same Pinecone index and embedding model as the policy-rules RAG
pipeline (services/canonicalization.py, services/detection.py) but writes
into a separate namespace (settings.PINECONE_MEMORY_NAMESPACE) so agent
memory never mixes into policy-document retrieval results.

Temporal facts (roadmap #35/#36): every fact records when it was observed
(`observed_at`). A fact may name the `attribute` it describes (for example
"screening_summary:Backend Engineer"); when a newer fact about the same
attribute arrives, consolidate_entity() marks the older one superseded
(`superseded_by`, `valid_to`) instead of deleting it. Normal retrieval returns
only current facts; `as_of=` answers "what did we know on that date".
Near-duplicate wording is consolidated the same way.
"""
import hashlib
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..config import settings
from ..services.canonicalization import get_pinecone_index
from ..services.detection import get_embedding_model


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def store_fact(entity_id: str, agent_type: str, fact_text: str, metadata: Optional[dict] = None,
               attribute: Optional[str] = None, observed_at: Optional[str] = None) -> bool:
    fact_text = (fact_text or "").strip()
    if not fact_text:
        return False
    try:
        index = get_pinecone_index()
        model = get_embedding_model()
        vector = model.encode(fact_text).tolist()

        fact_id = f"fact_{entity_id}_{hashlib.md5(fact_text.encode('utf-8')).hexdigest()[:12]}"
        payload = {
            "entity_id": entity_id,
            "agent_type": agent_type,
            "fact_text": fact_text[:2000],
            **(metadata or {}),
            "observed_at": observed_at or _now_iso(),
        }
        if attribute:
            payload["attribute"] = attribute[:200]
        index.upsert(
            vectors=[{"id": fact_id, "values": vector, "metadata": payload}],
            namespace=settings.PINECONE_MEMORY_NAMESPACE,
        )
        return True
    except Exception as e:
        print(f"[Semantic Memory Error]: Failed to store fact for {entity_id}: {e}")
        return False


def is_current(meta: Dict[str, Any], as_of: Optional[str] = None) -> bool:
    """Current now (not superseded), or, with `as_of`, already observed and
    not yet superseded at that moment. Facts stored before temporal metadata
    existed have no observed_at and count as always known."""
    if as_of is None:
        return not meta.get("superseded_by")
    observed = meta.get("observed_at")
    if observed and observed > as_of:
        return False
    valid_to = meta.get("valid_to")
    return not (valid_to and valid_to <= as_of)


def retrieve_facts(query_text: str, entity_id: Optional[str] = None, top_k: int = 5, entity_ids: Optional[list] = None,
                   as_of: Optional[str] = None, include_superseded: bool = False) -> list[dict]:
    """Facts closest in meaning to query_text. `entity_ids` (all of a
    person's memory keys, see memory.identity.subject_aliases) takes
    precedence over a single `entity_id`. Superseded facts are filtered out
    unless `include_superseded`; `as_of` (ISO time) returns what was current
    then."""
    try:
        index = get_pinecone_index()
        model = get_embedding_model()
        vector = model.encode(query_text).tolist()

        query_kwargs = {
            "vector": vector,
            "top_k": top_k if include_superseded else top_k * 3,  # room to filter out old facts
            "include_metadata": True,
            "namespace": settings.PINECONE_MEMORY_NAMESPACE,
        }
        if entity_ids:
            query_kwargs["filter"] = {"entity_id": {"$in": list(entity_ids)}}
        elif entity_id:
            query_kwargs["filter"] = {"entity_id": {"$eq": entity_id}}

        result = index.query(**query_kwargs)
        matches = result.get("matches", []) if isinstance(result, dict) else getattr(result, "matches", [])
        facts = []
        for m in matches:
            meta = m.get("metadata", {}) if isinstance(m, dict) else getattr(m, "metadata", {}) or {}
            score = m.get("score") if isinstance(m, dict) else getattr(m, "score", None)
            if not include_superseded and not is_current(meta, as_of):
                continue
            facts.append({"fact_text": meta.get("fact_text", ""), "entity_id": meta.get("entity_id"),
                          "agent_type": meta.get("agent_type"), "score": score,
                          "observed_at": meta.get("observed_at"), "attribute": meta.get("attribute"),
                          "superseded_by": meta.get("superseded_by")})
        return facts[:top_k]
    except Exception as e:
        print(f"[Semantic Memory Error]: Failed to retrieve facts for '{query_text[:40]}': {e}")
        return []


def delete_facts_for_entities(entity_ids: list) -> int:
    """Governance: removes every fact stored for any of these keys. Fact ids
    are `fact_<entity_id>_<hash>`, so they are found by id prefix (serverless
    Pinecone indexes cannot delete by metadata filter). Returns the number
    deleted; -1 if Pinecone could not be reached."""
    if not entity_ids:
        return 0
    try:
        index = get_pinecone_index()
        ns = settings.PINECONE_MEMORY_NAMESPACE
        deleted = 0
        for entity_id in entity_ids:
            ids: list = []
            for page in index.list(prefix=f"fact_{entity_id}_", namespace=ns):
                ids.extend(page if isinstance(page, list) else [page])
            for i in range(0, len(ids), 100):
                index.delete(ids=ids[i:i + 100], namespace=ns)
            deleted += len(ids)
        return deleted
    except Exception as e:
        print(f"[Semantic Memory Error]: delete failed: {type(e).__name__}: {e}")
        return -1


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", (text or "").lower())).strip()


def plan_consolidation(facts: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Pure: given [{id, fact_text, attribute?, observed_at?, superseded_by?}],
    decide which current facts are now superseded. Within one attribute, or
    one normalized wording, the most recently observed fact stays current and
    every older one points at it. Returns [{id, superseded_by, valid_to}]."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for f in facts:
        if f.get("superseded_by"):
            continue
        keys = []
        if f.get("attribute"):
            keys.append("a:" + str(f["attribute"]).lower())
        norm = _norm(f.get("fact_text", ""))
        if norm:
            keys.append("t:" + norm)
        for k in keys:
            groups.setdefault(k, []).append(f)
    updates: Dict[str, Dict[str, str]] = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        ordered = sorted(members, key=lambda f: (f.get("observed_at") or "", f["id"]))
        newest = ordered[-1]
        for old in ordered[:-1]:
            if old["id"] != newest["id"] and old["id"] not in updates:
                updates[old["id"]] = {"id": old["id"], "superseded_by": newest["id"],
                                      "valid_to": newest.get("observed_at") or _now_iso()}
    return list(updates.values())


def _list_fact_ids(index, entity_id: str, ns: str) -> List[str]:
    ids: List[str] = []
    for page in index.list(prefix=f"fact_{entity_id}_", namespace=ns):
        ids.extend(page if isinstance(page, list) else [page])
    return ids


def consolidate_entity(entity_ids: List[str]) -> Dict[str, Any]:
    """Applies plan_consolidation() to every fact stored for these keys.
    Older facts are updated in place (metadata only), never deleted, so
    history and `as_of` queries keep working. Fails open."""
    try:
        index = get_pinecone_index()
        ns = settings.PINECONE_MEMORY_NAMESPACE
        ids: List[str] = []
        for e in entity_ids or []:
            ids += _list_fact_ids(index, e, ns)
        facts: List[Dict[str, Any]] = []
        for i in range(0, len(ids), 100):
            res = index.fetch(ids=ids[i:i + 100], namespace=ns)
            vectors = res.get("vectors", {}) if isinstance(res, dict) else getattr(res, "vectors", {}) or {}
            for vid, v in vectors.items():
                meta = v.get("metadata", {}) if isinstance(v, dict) else getattr(v, "metadata", {}) or {}
                facts.append({"id": vid, **meta})
        updates = plan_consolidation(facts)
        for u in updates:
            index.update(id=u["id"], set_metadata={"superseded_by": u["superseded_by"], "valid_to": u["valid_to"]},
                         namespace=ns)
        return {"facts": len(facts), "superseded": len(updates)}
    except Exception as e:
        print(f"[Semantic Memory Warning]: consolidation skipped: {type(e).__name__}: {e}")
        return {"facts": 0, "superseded": 0, "error": type(e).__name__}
