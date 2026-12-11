"""Hybrid retrieval over one candidate's memory (roadmap #37).

Semantic search (Pinecone facts) is good at meaning ("worked on payments"
finds "built a Stripe integration") but misses exact terms such as a library
name or a number. Keyword search (BM25 over the candidate's stored session
summaries and transcripts) is the opposite. This runs both and merges them
with reciprocal rank fusion (RRF), so an item found by both ranks highest.

Each result says which retriever found it and at what rank. If Pinecone is
unreachable the keyword half still answers, and `sources` says so.
"""
import math
from typing import Any, Dict, List, Optional

from . import episodic_memory, identity, semantic_memory
from ..services.sparse_retrieval import _tokenize

RRF_K = 60


def bm25_rank(query: str, docs: List[str], k1: float = 1.5, b: float = 0.75) -> List[tuple]:
    """[(doc_index, score)] for docs with score > 0, best first."""
    q = _tokenize(query)
    toks = [_tokenize(d) for d in docs]
    if not q or not toks:
        return []
    n = len(toks)
    avgdl = (sum(len(t) for t in toks) / n) or 1.0
    df: Dict[str, int] = {}
    for t in toks:
        for term in set(t):
            df[term] = df.get(term, 0) + 1
    scores = []
    for i, t in enumerate(toks):
        tf: Dict[str, int] = {}
        for term in t:
            tf[term] = tf.get(term, 0) + 1
        s = 0.0
        for term in q:
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            s += idf * tf[term] * (k1 + 1) / (tf[term] + k1 * (1 - b + b * len(t) / avgdl))
        if s > 0:
            scores.append((i, s))
    return sorted(scores, key=lambda x: -x[1])


def rrf_merge(ranked_lists: Dict[str, List[str]], k: int = RRF_K) -> List[tuple]:
    """{retriever: [key best-first]} -> [(key, fused_score, {retriever: rank})]."""
    fused: Dict[str, float] = {}
    ranks: Dict[str, Dict[str, int]] = {}
    for name, keys in ranked_lists.items():
        for r, key in enumerate(keys, start=1):
            fused[key] = fused.get(key, 0.0) + 1.0 / (k + r)
            ranks.setdefault(key, {})[name] = r
    return sorted(((key, round(s, 5), ranks[key]) for key, s in fused.items()), key=lambda x: -x[1])


def _episode_passages(episodes: List[dict]) -> List[Dict[str, Any]]:
    passages = []
    for ep in episodes:
        when = (ep.get("ended_at") or ep.get("started_at") or "")[:10]
        base = {"source": f"{ep.get('agent_type') or 'session'} {when}".strip(), "session_id": ep.get("session_id")}
        if (ep.get("answer_summary") or "").strip():
            passages.append({**base, "text": ep["answer_summary"].strip()[:1200]})
        for turn in (ep.get("transcript") or [])[:80]:
            if turn.get("role") == "candidate" and (turn.get("text") or "").strip():
                passages.append({**base, "text": turn["text"].strip()[:600]})
    return passages


def search_candidate_memory(subject_id: str, query: str, top_k: int = 6,
                            include_transcripts: bool = True) -> Dict[str, Any]:
    query = (query or "").strip()
    if not query or not subject_id:
        return {"query": query, "results": [], "sources": {}}
    aliases = identity.subject_aliases(subject_id)
    canonical = next((a for a in aliases if a.startswith(identity.CANDIDATE_PREFIX)), aliases[0] if aliases else subject_id)

    items: Dict[str, Dict[str, Any]] = {}
    sources: Dict[str, str] = {}

    semantic_keys: List[str] = []
    try:
        facts = semantic_memory.retrieve_facts(query, entity_ids=aliases or [canonical], top_k=top_k * 2)
        sources["semantic"] = "ok"
    except Exception as e:
        facts = []
        sources["semantic"] = f"unavailable ({type(e).__name__})"
    for f in facts:
        text = (f.get("fact_text") or "").strip()
        if not text:
            continue
        key = "t:" + text[:200].lower()
        items.setdefault(key, {"text": text[:1200], "source": f"fact ({f.get('agent_type') or 'memory'})",
                               "observed_at": f.get("observed_at")})
        semantic_keys.append(key)

    keyword_keys: List[str] = []
    try:
        episodes = episodic_memory.get_episodes_for_subject(canonical, limit=20, aliases=aliases,
                                                            with_transcript=include_transcripts)
        passages = _episode_passages(episodes)
        sources["keyword"] = "ok"
    except Exception as e:
        passages = []
        sources["keyword"] = f"unavailable ({type(e).__name__})"
    for idx, _score in bm25_rank(query, [p["text"] for p in passages])[: top_k * 2]:
        p = passages[idx]
        key = "t:" + p["text"][:200].lower()
        items.setdefault(key, {"text": p["text"], "source": p["source"], "session_id": p.get("session_id")})
        keyword_keys.append(key)

    merged = rrf_merge({"semantic": semantic_keys, "keyword": keyword_keys})[:top_k]
    results = [{**items[key], "score": score, "found_by": ranks} for key, score, ranks in merged]
    return {"query": query, "subject_id": canonical, "results": results, "sources": sources}
