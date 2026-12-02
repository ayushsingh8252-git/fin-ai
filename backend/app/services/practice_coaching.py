"""Coaching feedback for Students > Mock Interview (practice mode).

Runs alongside — never instead of — interview_service.generate_evaluation,
so the HR report's fields and its overall_score formula stay untouched. The
HR report answers "should we hire?"; this answers "how do I answer better?".

Grounding rules:
- Question/answer pairs are built here from the transcript and only the
  feedback comes from the LLM, matched back by index — the report never shows
  a "quote" the candidate didn't say.
- "Confidence" is read from the wording of the answers only (hedging, vague
  claims, ownership). No voice or video signal is used, and the label says so.
"""
from typing import Any, Dict, List, Optional

from .llm_service import generate_json_resilient as generate_json

MAX_PAIRS = 10
MAX_ANSWER_CHARS = 1200

COACHING_SYSTEM_INSTRUCTION = """You are an expert interview coach reviewing a candidate's PRACTICE interview for the role of "{role_title}". Be specific, honest and constructive. Judge ONLY what the candidate actually said — never invent details, and never credit knowledge they didn't show.
{jd_context}{skills_context}
The interview is given as numbered question/answer pairs. Return ONLY a JSON object with this exact shape:
{{
  "technical_accuracy_score": <0-100 integer: correctness and depth of technical content; null if no answer had technical content>,
  "answer_structure_score": <0-100 integer: how well answers follow Situation-Task-Action-Result or another clear structure>,
  "confidence_from_wording": "<1-2 sentences on how confident the WORDING sounds (hedging, vague claims, ownership of results). Do not mention voice, tone or body language.>",
  "per_question": [
    {{
      "index": <pair number>,
      "star_score": <0-100 integer>,
      "what_worked": "<one specific thing that was good, or empty string if nothing>",
      "what_was_missing": "<the most important missing element: a metric, the result, a concrete example, a technical detail...>",
      "stronger_answer": "<a stronger 3-5 sentence first-person answer — see the STRONGER ANSWER RULES below>"
    }}
  ],
  "knowledge_gaps": [
    {{"skill": "<skill required by the role/JD>", "evidence": "<what in the answers showed the gap, or 'never came up'>"}}
  ],
  "practice_next": ["<a specific interview question this candidate should practice next for this role>", "..."]
}}
Include one per_question entry for EVERY pair. Keep knowledge_gaps to at most 5 items and practice_next to exactly 5 questions.

STRONGER ANSWER RULES (the candidate may read the answer out in a real interview, so it must stay true):
- Reuse ONLY facts the candidate actually said in that answer or elsewhere in the interview, plus the resume skills listed above.
- Every other specific — a table or schema, a design decision, a tool or technology, a number, a result — must be a bracketed placeholder describing what to fill in, e.g. [the main tables you designed and how they relate], [how much faster it got, e.g. p95 latency before/after], [one concrete trade-off you made].
- Never write a specific technical detail, metric or outcome the candidate did not state. When the answer was vague or off-topic, the stronger answer is mostly a fill-in structure (Situation, Task, Action, Result) with placeholders — that is correct and expected."""


def _qa_pairs(history: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Pairs each candidate answer with the interviewer line right before it."""
    pairs: List[Dict[str, str]] = []
    last_question: Optional[str] = None
    for turn in history:
        text = (turn.get("text") or "").strip()
        if not text:
            continue
        if turn.get("role") == "interviewer":
            last_question = text
        elif turn.get("role") == "candidate" and last_question:
            pairs.append({"question": last_question, "answer": text[:MAX_ANSWER_CHARS]})
            last_question = None
    return pairs[:MAX_PAIRS]


def _score(value: Any) -> Optional[int]:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return None


def _text(value: Any, limit: int = 1200) -> str:
    return str(value or "").strip()[:limit]


def generate_practice_coaching(
    history: List[Dict[str, str]],
    role_title: str = "the open role",
    jd_text: Optional[str] = None,
    resume_skills: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Returns the coaching dict, or None when there's nothing to coach on or
    the LLM failed (the caller still returns the regular evaluation)."""
    pairs = _qa_pairs(history)
    if not pairs:
        return None

    jd_context = f"\nThe job description:\n{jd_text.strip()[:6000]}\n" if jd_text and jd_text.strip() else ""
    skills_context = f"\nSkills on the candidate's resume: {', '.join(resume_skills[:30])}\n" if resume_skills else ""
    system_instruction = COACHING_SYSTEM_INSTRUCTION.format(
        role_title=role_title, jd_context=jd_context, skills_context=skills_context,
    )
    prompt = "\n\n".join(
        f"Pair {i + 1}\nQuestion: {p['question']}\nAnswer: {p['answer']}" for i, p in enumerate(pairs)
    )

    try:
        raw = generate_json(prompt, system_instruction)
        if not isinstance(raw, dict):
            raise ValueError("coaching response was not a JSON object")
    except Exception as e:
        print(f"[Practice Coaching Error] {type(e).__name__}: {e}")
        return None

    feedback_by_index: Dict[int, Dict[str, Any]] = {}
    for item in raw.get("per_question") or []:
        if isinstance(item, dict):
            try:
                feedback_by_index[int(item.get("index"))] = item
            except (TypeError, ValueError):
                continue

    per_question = []
    for i, pair in enumerate(pairs, start=1):
        fb = feedback_by_index.get(i, {})
        per_question.append({
            "question": pair["question"],
            "answer": pair["answer"],
            "star_score": _score(fb.get("star_score")),
            "what_worked": _text(fb.get("what_worked"), 400),
            "what_was_missing": _text(fb.get("what_was_missing"), 400),
            "stronger_answer": _text(fb.get("stronger_answer"), 1500),
        })

    gaps = []
    for g in raw.get("knowledge_gaps") or []:
        if isinstance(g, dict) and _text(g.get("skill")):
            gaps.append({"skill": _text(g.get("skill"), 80), "evidence": _text(g.get("evidence"), 300)})

    practice_next = [_text(q, 300) for q in (raw.get("practice_next") or []) if _text(q)]

    return {
        "technical_accuracy_score": _score(raw.get("technical_accuracy_score")),
        "answer_structure_score": _score(raw.get("answer_structure_score")),
        "confidence_from_wording": _text(raw.get("confidence_from_wording"), 400),
        "per_question": per_question,
        "knowledge_gaps": gaps[:5],
        "practice_next": practice_next[:5],
    }
