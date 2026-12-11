"""AI coding evaluator (roadmap #8).

Three independent signals, each reported with whether it actually ran:

  1. Execution (correctness against tests). Candidate code is NEVER run on
     this server. It runs only in an external sandbox (a Piston-compatible
     API at settings.CODE_SANDBOX_URL). With no sandbox configured the
     result says "not_executed" and execution contributes nothing.
  2. Static analysis. Python is parsed with `ast` (parsing never executes
     code): syntax validity, functions, branches, approximate cyclomatic
     complexity, nesting depth, comment ratio. Other languages get line
     metrics only.
  3. LLM review: correctness, code quality, time/space complexity and
     security issues, grounded in the submitted code.

The overall score is a weighted mean over the signals that really ran;
`signals_used` lists them, so a score without execution is never presented
as test-verified.
"""
import ast
import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from ..config import settings
from .llm_service import generate_json_resilient as generate_json

logger = logging.getLogger(__name__)

MAX_CODE_CHARS = 60_000
WEIGHTS = {"execution": 0.5, "review": 0.35, "static": 0.15}

REVIEW_SYSTEM_INSTRUCTION = """You are a senior engineer reviewing a candidate's take-home code submission.
Judge ONLY the code shown. Never assume behaviour that is not in the code. Be specific and fair.
Return ONLY a JSON object with this exact shape:
{
  "correctness_score": <0-100 integer: does the code solve the stated task, including edge cases>,
  "quality_score": <0-100 integer: readability, naming, structure, error handling, tests>,
  "complexity": {"time": "<Big-O of the main algorithm>", "space": "<Big-O>", "assessment": "<one sentence: appropriate for the task or not>"},
  "security_issues": ["<concrete issue with where it is>", "..."],
  "strengths": ["<specific strength>", "..."],
  "issues": ["<specific bug or weakness with where it is>", "..."],
  "demonstrated_skills": ["<skill clearly shown in the code, e.g. 'FastAPI', 'SQL joins', 'unit testing'>", "..."],
  "summary": "<2-3 sentence verdict>"
}
At most 5 items in each list."""


# ── 1. Execution (external sandbox only) ─────────────────────────────────

PISTON_LANGUAGES = {"python": "python", "javascript": "javascript", "typescript": "typescript",
                    "java": "java", "go": "go", "cpp": "c++", "c": "c", "rust": "rust"}


def _run_in_sandbox(language: str, code: str, stdin: str = "") -> Dict[str, Any]:
    url = (getattr(settings, "CODE_SANDBOX_URL", "") or "").rstrip("/")
    payload = json.dumps({
        "language": PISTON_LANGUAGES.get(language, language), "version": "*",
        "files": [{"content": code}], "stdin": stdin,
        "run_timeout": 5000, "compile_timeout": 10000,
    }).encode()
    req = urllib.request.Request(f"{url}/api/v2/execute", data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def execute_tests(language: str, code: str, test_cases: List[Dict[str, str]]) -> Dict[str, Any]:
    """Runs each {input, expected_output} case in the sandbox. Returns
    status not_executed when no sandbox is configured or there are no tests."""
    if not getattr(settings, "CODE_SANDBOX_URL", ""):
        return {"status": "not_executed", "reason": "No code sandbox is configured (CODE_SANDBOX_URL), so the code was not run."}
    if not test_cases:
        return {"status": "not_executed", "reason": "The assessment has no test cases to run."}
    if language not in PISTON_LANGUAGES:
        return {"status": "not_executed", "reason": f"Running {language} code is not supported."}
    results = []
    for i, case in enumerate(test_cases[:20]):
        try:
            out = _run_in_sandbox(language, code, case.get("input", ""))
            run = out.get("run") or {}
            got = (run.get("stdout") or "").strip()
            want = str(case.get("expected_output", "")).strip()
            results.append({"case": i + 1, "passed": got == want and run.get("code", 0) == 0,
                            "expected": want[:500], "got": got[:500], "stderr": (run.get("stderr") or "")[:500]})
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            return {"status": "error", "reason": f"The sandbox could not be reached ({type(e).__name__})."}
    passed = sum(1 for r in results if r["passed"])
    return {"status": "executed", "passed": passed, "total": len(results),
            "score": round(100 * passed / len(results)) if results else None, "cases": results}


# ── 2. Static analysis ───────────────────────────────────────────────────

_BRANCH_NODES = (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.BoolOp, ast.ExceptHandler,
                 ast.IfExp, ast.comprehension, ast.Match if hasattr(ast, "Match") else ast.If)


def _depth(node: ast.AST, level: int = 0) -> int:
    nested = (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    child_depths = [_depth(c, level + 1 if isinstance(c, nested) else level) for c in ast.iter_child_nodes(node)]
    return max([level, *child_depths])


def static_analysis(language: str, code: str) -> Dict[str, Any]:
    lines = code.splitlines()
    code_lines = [l for l in lines if l.strip()]
    comment_prefix = "#" if language == "python" else "//"
    comments = [l for l in code_lines if l.strip().startswith(comment_prefix)]
    base = {"lines": len(lines), "code_lines": len(code_lines),
            "comment_ratio": round(len(comments) / len(code_lines), 2) if code_lines else 0.0}
    if language != "python":
        return {**base, "status": "line_metrics_only", "score": None}
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return {**base, "status": "syntax_error", "syntax_valid": False, "error": f"line {e.lineno}: {e.msg}", "score": 0}

    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    per_func = []
    for f in funcs:
        cc = 1 + sum(1 for n in ast.walk(f) if isinstance(n, _BRANCH_NODES))
        per_func.append({"name": f.name, "complexity": cc, "lines": (getattr(f, "end_lineno", f.lineno) - f.lineno + 1),
                         "has_docstring": ast.get_docstring(f) is not None})
    max_cc = max((p["complexity"] for p in per_func), default=1)
    depth = _depth(tree)
    has_tests = bool(re.search(r"\bdef test_|\bunittest\b|\bpytest\b|\bassert\b", code))
    # Score: start at 100, subtract for things reviewers consistently flag.
    score = 100
    score -= max(0, max_cc - 10) * 4          # very branchy functions
    score -= max(0, depth - 4) * 5            # deep nesting
    score -= 10 if per_func and not any(p["has_docstring"] for p in per_func) else 0
    score -= 10 if not has_tests else 0
    score -= 10 if any(p["lines"] > 80 for p in per_func) else 0
    return {**base, "status": "analyzed", "syntax_valid": True, "functions": len(funcs),
            "classes": sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef)),
            "max_cyclomatic_complexity": max_cc, "max_nesting_depth": depth, "has_tests": has_tests,
            "per_function": per_func[:30], "score": max(0, min(100, score))}


# ── 3. LLM review ────────────────────────────────────────────────────────

def _clean(v: Any, n: int = 5) -> List[str]:
    return [str(x).strip()[:300] for x in (v if isinstance(v, list) else []) if str(x).strip()][:n]


def llm_review(task: str, language: str, code: str) -> Dict[str, Any]:
    prompt = f"Task given to the candidate:\n{task.strip()[:4000]}\n\nLanguage: {language}\n\nSubmitted code:\n```\n{code[:MAX_CODE_CHARS]}\n```"
    try:
        r = generate_json(prompt, REVIEW_SYSTEM_INSTRUCTION)
        if not isinstance(r, dict):
            raise ValueError("not an object")
    except Exception as e:
        return {"status": "unavailable", "reason": f"AI review failed ({type(e).__name__})."}

    def score(k):
        try:
            return max(0, min(100, int(r.get(k))))
        except (TypeError, ValueError):
            return None

    c, q = score("correctness_score"), score("quality_score")
    cx = r.get("complexity") if isinstance(r.get("complexity"), dict) else {}
    return {
        "status": "reviewed", "correctness_score": c, "quality_score": q,
        "score": round(0.65 * c + 0.35 * q) if c is not None and q is not None else None,
        "complexity": {"time": str(cx.get("time") or ""), "space": str(cx.get("space") or ""),
                       "assessment": str(cx.get("assessment") or "")},
        "security_issues": _clean(r.get("security_issues")), "strengths": _clean(r.get("strengths")),
        "issues": _clean(r.get("issues")), "demonstrated_skills": _clean(r.get("demonstrated_skills"), 8),
        "summary": str(r.get("summary") or "").strip(),
    }


# ── Combined ─────────────────────────────────────────────────────────────

def detect_language(code: str, filename: Optional[str] = None) -> str:
    ext = (filename or "").rsplit(".", 1)[-1].lower() if filename and "." in filename else ""
    by_ext = {"py": "python", "js": "javascript", "ts": "typescript", "java": "java", "go": "go",
              "cpp": "cpp", "cc": "cpp", "c": "c", "rs": "rust"}
    if ext in by_ext:
        return by_ext[ext]
    if re.search(r"^\s*(def |import |from \w+ import)", code, re.M):
        return "python"
    if re.search(r"\b(function|const|let)\b.*=>|console\.log", code):
        return "javascript"
    if "public static void main" in code:
        return "java"
    if re.search(r"^\s*package main|func main\(\)", code, re.M):
        return "go"
    return "unknown"


def evaluate_code(task: str, code: str, language: Optional[str] = None,
                  test_cases: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    code = (code or "")[:MAX_CODE_CHARS]
    if not code.strip():
        raise ValueError("No code was submitted.")
    language = (language or detect_language(code)).lower()
    execution = execute_tests(language, code, test_cases or [])
    static = static_analysis(language, code)
    review = llm_review(task, language, code)

    parts = {"execution": execution.get("score") if execution.get("status") == "executed" else None,
             "review": review.get("score"), "static": static.get("score")}
    used = {k: v for k, v in parts.items() if v is not None}
    overall = round(sum(WEIGHTS[k] * v for k, v in used.items()) / sum(WEIGHTS[k] for k in used)) if used else None
    return {
        "language": language, "overall_score": overall, "signals_used": sorted(used),
        "test_verified": "execution" in used,
        "execution": execution, "static_analysis": static, "review": review,
        "demonstrated_skills": review.get("demonstrated_skills", []),
    }
