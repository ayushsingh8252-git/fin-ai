"""Explainable hiring decision summary (roadmap #19).

One page per candidate: strengths, gaps, risks and open questions, each
backed by a numbered evidence item drawn from stored results (resume match,
interviews, assessments, skill verification, consistency check, fraud scan).
The LLM may only cite evidence ids it was given; claims citing anything else
are dropped. When the LLM is unavailable a deterministic summary built from
the same evidence is returned, marked generated_by="rules".

It recommends; it does not decide. Stage changes stay with the recruiter.
"""
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from ..models import Application
from . import candidate_evidence, cross_interview, hiring_policy, ranking, skill_verification
from .llm_service import generate_json_resilient as generate_json

SUMMARY_SYSTEM_INSTRUCTION = """You write a hiring decision summary for a recruiter from numbered evidence items.
Use ONLY the evidence given. Every point must cite at least one evidence id like "E3". Never mention age, gender, ethnicity, religion, disability, family status or anything not job-related.
Return ONLY a JSON object:
{"headline": "<one sentence overall picture>",
 "strengths": [{"point": "<strength>", "evidence": ["E1"]}],
 "gaps": [{"point": "<gap or weakness>", "evidence": ["E2"]}],
 "risks": [{"point": "<risk to check>", "evidence": ["E4"]}],
 "open_questions": ["<question the recruiter should still answer>"],
 "recommendation": "<one of: Advance, Hold for more evidence, Do not advance>",
 "recommendation_reason": "<one sentence citing evidence ids>"}
At most 4 items per list."""


def build_evidence(ev: Dict[str, Any], skills: Dict[str, Any], consistency: Dict[str, Any],
                   ranked: Dict[str, Any]) -> List[Dict[str, str]]:
    items: List[Dict[str, str]] = []

    def add(source: str, text: str) -> None:
        items.append({"id": f"E{len(items) + 1}", "source": source, "text": text})

    rm = ev["resume_match"]
    if rm["score"] is not None:
        add("resume match", f"Resume matched the job at {round(rm['score'])}/100 ({rm.get('recommendation') or 'no label'}).")
    if rm["matched_skills"]:
        add("resume match", "Resume skills matching the job: " + ", ".join(rm["matched_skills"][:8]) + ".")
    if rm["missing_skills"]:
        add("resume match", "Job skills missing from the resume: " + ", ".join(rm["missing_skills"][:8]) + ".")
    for i, iv in enumerate(ev["interviews"], start=1):
        label = f"{iv['source']} #{i}"
        if iv.get("score") is not None:
            add(label, f"Scored {iv['score']}/100, verdict {iv.get('verdict') or 'none'}. {iv.get('summary') or ''}".strip())
        for s in iv.get("strengths", [])[:3]:
            add(label, f"Strength noted: {s}")
        for g in iv.get("gaps", [])[:3]:
            add(label, f"Gap noted: {g}")
        for c in iv.get("competencies", [])[:5]:
            if c.get("score") is not None:
                add(label, f"Competency {c.get('name')}: {c.get('score')}/5. {c.get('evidence') or ''}".strip())
    for i, a in enumerate(ev["assessments"], start=1):
        if a.get("score") is not None:
            verified = "test-verified" if a.get("test_verified") else "not test-verified"
            add(f"assessment #{i}", f"Assessment scored {a['score']}/100 ({verified}). {a.get('summary') or ''}".strip())
        for issue in a.get("issues", [])[:2]:
            add(f"assessment #{i}", f"Code issue: {issue}")
    c = skills.get("counts", {})
    if skills.get("has_evidence"):
        add("skill verification", f"Required skills verified: {skills['required_verified']}. "
            f"{c.get('verified', 0)} verified, {c.get('contradicted', 0)} contradicted, {c.get('unverified', 0)} not yet checked.")
    for f in consistency.get("findings", [])[:4]:
        add("consistency check", f"{f['topic']}: {f['source_a']} says \"{f['quote_a']}\", {f['source_b']} says \"{f['quote_b']}\".")
    fraud = ev.get("fraud") or {}
    if fraud.get("verdict"):
        add("fraud scan", f"Fraud scan verdict {fraud['verdict'].replace('_', ' ')} (risk {fraud.get('risk_score')}).")
    if ranked.get("composite_score") is not None:
        add("ranking", f"Composite rank score {ranked['composite_score']}/100 using {ranked['coverage']} signals.")
    return items


def _rules_summary(evidence: List[Dict[str, str]], ranked: Dict[str, Any], skills: Dict[str, Any],
                   consistency: Dict[str, Any], ev: Dict[str, Any]) -> Dict[str, Any]:
    def pick(word):
        return [{"point": e["text"], "evidence": [e["id"]]} for e in evidence if word in e["text"]][:4]

    risks = pick("Fraud scan verdict likely") + pick("contradicted") + [
        {"point": e["text"], "evidence": [e["id"]]} for e in evidence if e["source"] == "consistency check"][:3]
    score = ranked.get("composite_score")
    if ranked.get("fraud_flagged"):
        rec, why = "Do not advance", "The fraud scan judged the documents likely fraudulent."
    elif score is None or ranked["coverage"].startswith("1"):
        rec, why = "Hold for more evidence", "Only one hiring signal is available so far."
    elif score >= 70:
        rec, why = "Advance", f"Composite score {score}/100 across {ranked['coverage']} signals."
    else:
        rec, why = "Hold for more evidence", f"Composite score {score}/100 across {ranked['coverage']} signals."
    unverified = [s["skill"] for s in skills.get("skills", []) if s["required"] and s["status"] in ("unverified", "not_claimed")]
    return {
        "headline": f"{ev['candidate']['name'] or 'Candidate'}: {rec.lower()} ({why})",
        "strengths": pick("Strength") + pick("matching the job"),
        "gaps": pick("Gap") + pick("missing"),
        "risks": risks[:4],
        "open_questions": [f"Is {s} evidenced anywhere yet?" for s in unverified[:3]]
        + [f["suggested_question"] for f in consistency.get("findings", [])[:2] if f.get("suggested_question")],
        "recommendation": rec, "recommendation_reason": why,
    }


def summarize(db: Session, app: Application) -> Dict[str, Any]:
    ev = candidate_evidence.collect(db, app)
    skills = skill_verification.verify(ev)
    consistency = cross_interview.check(ev)
    job_weights = ranking.normalize_weights(ev["job"].get("ranking_weights"))
    ranked = ranking.score_application(ev, job_weights)
    evidence = build_evidence(ev, skills, consistency, ranked)
    base = {"application_id": app.id, "evidence": evidence, "ranking": ranked, "skill_verification": skills,
            "consistency": consistency, "decided_by": "recruiter (this is a recommendation only)"}
    if not evidence:
        return {**base, "generated_by": "none", "headline": "No results recorded for this candidate yet.",
                "strengths": [], "gaps": [], "risks": [], "open_questions": [], "recommendation": None,
                "recommendation_reason": None}

    valid = {e["id"] for e in evidence}
    # #24: hiring policy is context for the recommendation, not evidence about
    # the candidate, so it is listed separately and cannot be cited as an E-id.
    policies = hiring_policy.hiring_policies(db, extra_terms=[ev["job"].get("title") or ""], limit=4)
    base["policy_refs"] = policies
    try:
        prompt = ("Evidence:\n" + "\n".join(f"{e['id']} [{e['source']}]: {e['text']}" for e in evidence)
                  + "\n\n" + hiring_policy.prompt_block(policies))
        r = generate_json(prompt, SUMMARY_SYSTEM_INSTRUCTION)
        if not isinstance(r, dict):
            raise ValueError("not an object")

        def cited(items):
            out = []
            for it in (items or [])[:4]:
                if isinstance(it, dict):
                    ids = [x for x in (it.get("evidence") or []) if x in valid]
                    if ids and str(it.get("point") or "").strip():
                        out.append({"point": str(it["point"]).strip()[:400], "evidence": ids})
            return out

        rec = r.get("recommendation") if r.get("recommendation") in ("Advance", "Hold for more evidence", "Do not advance") else None
        return {**base, "generated_by": "ai", "headline": str(r.get("headline") or "").strip()[:400],
                "strengths": cited(r.get("strengths")), "gaps": cited(r.get("gaps")), "risks": cited(r.get("risks")),
                "open_questions": [str(q)[:300] for q in (r.get("open_questions") or [])][:4],
                "recommendation": rec, "recommendation_reason": str(r.get("recommendation_reason") or "")[:400]}
    except Exception:
        return {**base, "generated_by": "rules", **_rules_summary(evidence, ranked, skills, consistency, ev)}
