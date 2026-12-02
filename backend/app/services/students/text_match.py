"""Deterministic text checks behind the Interview Ready report.

Everything here is plain string logic, not an LLM: it decides whether a
model-written quote really appears in the resume, whether a tailored bullet
introduces numbers the resume never had, and how many JD keywords a resume
covers. These checks are what let the report claim "no invented facts".
"""
import re
from typing import Dict, Iterable, List, Optional

# Common spellings of the same skill. Matching is two-way: a JD asking for
# "PostgreSQL" is covered by a resume that says "Postgres", and vice versa.
_ALIASES: Dict[str, List[str]] = {
    "javascript": ["js", "java script"],
    "typescript": ["ts"],
    "postgresql": ["postgres", "psql"],
    "kubernetes": ["k8s"],
    "node.js": ["nodejs", "node js", "node"],
    "react": ["react.js", "reactjs"],
    "next.js": ["nextjs", "next js"],
    "vue": ["vue.js", "vuejs"],
    "ci/cd": ["cicd", "ci cd", "continuous integration", "continuous delivery", "continuous deployment"],
    "machine learning": ["ml"],
    "artificial intelligence": ["ai"],
    "natural language processing": ["nlp"],
    "large language models": ["llm", "llms", "large language model"],
    "amazon web services": ["aws"],
    "google cloud": ["gcp", "google cloud platform"],
    "microsoft azure": ["azure"],
    "rest api": ["rest", "restful", "rest apis", "restful api", "restful apis"],
    "c++": ["cpp"],
    "c#": ["csharp", "c sharp"],
    "golang": ["go"],
    "scikit-learn": ["sklearn", "scikit learn"],
    "tensorflow": ["tf"],
    "github actions": ["gh actions"],
    "object oriented programming": ["oop", "oops"],
    "data structures and algorithms": ["dsa", "data structures"],
}
_ALIAS_GROUPS: List[set] = []
for canon, alts in _ALIASES.items():
    _ALIAS_GROUPS.append({canon, *alts})


def normalize(text: str) -> str:
    """Lowercase, unify quotes/dashes, keep + # . / (C++, C#, Node.js, CI/CD),
    and collapse every other run of punctuation/whitespace into one space —
    PDF text breaks lines mid-sentence, so whitespace can't be trusted."""
    text = (text or "").lower()
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[‐-―−]", "-", text)
    text = re.sub(r"[^a-z0-9+#./\- ]+", " ", text)
    text = re.sub(r"(?<![a-z0-9])[.\-/]|[.\-/](?![a-z0-9])", " ", text)  # stray punctuation, not inside tokens
    return re.sub(r"\s+", " ", text).strip()


def _variants(term: str) -> set:
    t = normalize(term)
    out = {t}
    for group in _ALIAS_GROUPS:
        if t in group:
            out |= group
    return {v for v in out if v}


def contains_term(haystack_norm: str, term: str) -> bool:
    """Whole-word match of a skill (or any alias of it) in normalized text."""
    for v in _variants(term):
        # "." before the term means it's the tail of a dotted name — "js" in
        # "node.js" is not JavaScript, "net" in "asp.net" is not .NET.
        if re.search(rf"(?<![a-z0-9+#.]){re.escape(v)}(?![a-z0-9+#])", haystack_norm):
            return True
    return False


def keyword_coverage(text: str, keywords: Iterable[str]) -> Dict[str, object]:
    norm = normalize(text)
    seen, matched, missing = set(), [], []
    for k in keywords:
        k = (k or "").strip()
        if not k or normalize(k) in seen:
            continue
        seen.add(normalize(k))
        (matched if contains_term(norm, k) else missing).append(k)
    total = len(matched) + len(missing)
    return {
        "matched": matched,
        "missing": missing,
        "percent": round(100 * len(matched) / total) if total else None,
    }


def quote_in_text(quote: str, text_norm: str, min_chars: int = 12) -> bool:
    """True when the model's quote (normalized) appears in the resume. Very
    short quotes prove nothing, so they don't count as verified."""
    q = normalize(quote)
    return len(q) >= min_chars and q in text_norm


_NUMBER_RE = re.compile(r"(?<![a-z])\d[\d,]*(?:\.\d+)?\s*(?:%|x|k|m|cr|lpa|\+)?", re.I)


def numbers_in(text: str) -> List[str]:
    out = []
    for m in _NUMBER_RE.finditer(text or ""):
        n = re.sub(r"[,\s]", "", m.group(0).lower())
        if n:
            out.append(n)
    return out


# Quantities written as words ("thousands of requests") are claims too — a
# digit-only check let them through (seen live in outreach emails).
_QUANTITY_WORDS = re.compile(r"\b(hundreds?|thousands?|millions?|billions?|lakhs?|crores?|dozens?)\b", re.I)


def numbers_supported(candidate: str, source_norm_compact: str) -> bool:
    """Every number in `candidate` (a model-written bullet) must also appear
    somewhere in the original resume. `source_norm_compact` is the resume
    lowercased with commas/whitespace removed (see compact())."""
    for n in numbers_in(candidate):
        bare = re.sub(r"[%xkm+]|cr|lpa", "", n) or n
        if bare not in source_norm_compact:
            return False
    for word in _QUANTITY_WORDS.findall(candidate or ""):
        if word.lower().rstrip("s") not in source_norm_compact:
            return False
    return True


def compact(text: str) -> str:
    return re.sub(r"[,\s]", "", (text or "").lower())


def token_overlap(candidate: str, source_norm: str) -> float:
    """Share of the candidate's meaningful words (4+ chars) found in the
    source — a loose 'is this reworded from the resume?' signal."""
    words = [w for w in normalize(candidate).split() if len(w) >= 4]
    if not words:
        return 0.0
    source_words = set(source_norm.split())
    return sum(1 for w in words if w in source_words) / len(words)


def domain_of(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    m = re.match(r"^(?:https?://)?(?:www\.)?([^/:?#]+)", url.strip().lower())
    host = m.group(1) if m else None
    return host if host and "." in host else None
