"""Online evals — samples recent LIVE Langfuse traces per workflow and scores
them with cheap heuristics (all workflows) plus a coarse LLM-judge
groundedness check (RAG only, a smaller sample on top of the heuristic
sample). Complements scripts/evaluate_rag.py's offline fixed-question-set
run, which never sees real production traffic.

No-op whenever Langfuse isn't configured (get_langfuse() is None) — this
module is only ever invoked from main.py's background loop or the manual
/evals/online/run-once endpoint, never from a request's own critical path,
so there is no request to keep fast here; the fail-open convention instead
exists so one bad trace or one Langfuse API hiccup never kills the batch or
the loop that calls this repeatedly.
"""
import json
import logging
import random
import uuid
import warnings
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from ..config import settings
from ..database import SessionLocal
from ..models import OnlineEvalResult
from .llmops import get_langfuse, llmops_context
from .llm_service import generate_json_resilient

logger = logging.getLogger(__name__)

WORKFLOW_TYPES = ["rag", "fraud", "interview", "screening", "telephonic"]

# Langfuse Cloud removed the v3 trace list API (GET /api/public/traces) on
# 2026-11-16. Traces are now rebuilt from the v2 observations endpoint
# (lf.api.observations.get_many): filter rows by the trace tag, group them by
# trace_id, and read output/latency from the trace's root observation.
MAX_TRACES_PER_WORKFLOW = 50
_OBS_PAGE_SIZE = 1000
_MAX_PAGES = 10


@dataclass
class TraceView:
    """The few trace-level fields the checks below read, rebuilt from v2
    observation rows (there is no trace object in the v2 API)."""
    id: str
    output: Any = None
    latency: Optional[float] = None  # seconds, like the old trace.latency


def _parse_io(value: Any) -> Any:
    """v2 returns input/output as raw strings; decode JSON when it is JSON."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return value
    return value


def _traces_from_observations(rows: list) -> list[TraceView]:
    """Group v2 observation rows into traces. The root row is the one flagged
    is_root_observation (SDK roots can keep a parent id), else the one with
    no parent. Order: most recent trace first."""
    by_trace: dict[str, list] = {}
    for r in rows:
        tid = getattr(r, "trace_id", None)
        if tid:
            by_trace.setdefault(tid, []).append(r)
    traces = []
    for tid, obs in by_trace.items():
        root = (next((o for o in obs if getattr(o, "is_root_observation", None)), None)
                or next((o for o in obs if not getattr(o, "parent_observation_id", None)), None))
        # Trace latency = first start to last end across its rows, like the old
        # trace.latency. The root row alone is often just the input guardrail
        # (~0 s), so its own latency is only a fallback.
        starts = [o.start_time for o in obs if getattr(o, "start_time", None)]
        ends = [o.end_time for o in obs if getattr(o, "end_time", None)]
        if starts and ends:
            latency = max(0.0, (max(ends) - min(starts)).total_seconds())
        else:
            latency = getattr(root, "latency", None) if root is not None else None
        first = min((o.start_time for o in obs if getattr(o, "start_time", None)), default=None)
        traces.append((first, TraceView(id=tid, output=_parse_io(getattr(root, "output", None)) if root else None,
                                        latency=latency)))
    traces.sort(key=lambda x: x[0] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return [t for _, t in traces]


def _list_traces(lf, tag: str, since: datetime, until: datetime, max_traces: int = MAX_TRACES_PER_WORKFLOW) -> list[TraceView]:
    """Recent traces carrying `tag`, via the v2 observations endpoint. Pages
    until `max_traces` distinct traces are seen or results run out."""
    tag_filter = json.dumps([{"type": "arrayOptions", "column": "tags", "operator": "any of", "value": [tag]}])
    rows: list = []
    cursor = None
    for _ in range(_MAX_PAGES):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            resp = lf.api.observations.get_many(
                filter=tag_filter, from_start_time=since, to_start_time=until,
                fields="core,basic,time,io,metrics", limit=_OBS_PAGE_SIZE, cursor=cursor,
            )
        rows.extend(resp.data or [])
        cursor = getattr(getattr(resp, "meta", None), "cursor", None)
        if not cursor or len({getattr(r, "trace_id", None) for r in rows}) > max_traces:
            break
    return _traces_from_observations(rows)[:max_traces]

_GROUNDEDNESS_PROMPT = """You are a strict QA auditor for an AI system's answer. \
You will see the full prompt (including any retrieved context) given to the \
model, and the model's raw output. Judge only whether the output is a \
plausible, on-topic response consistent with the given context — not whether \
it is a perfect answer. Respond with strict JSON only: \
{{"grounded": true|false, "reason": "<one short sentence>"}}.

PROMPT GIVEN TO THE MODEL:
{prompt}

MODEL OUTPUT:
{output}
"""


def _already_scored_trace_ids(db, since: datetime) -> set[str]:
    rows = (
        db.query(OnlineEvalResult.langfuse_trace_id)
        .filter(OnlineEvalResult.check_name == "has_output", OnlineEvalResult.created_at >= since)
        .all()
    )
    return {r[0] for r in rows}


def _persist_and_score(db, lf, *, trace_id: str, workflow_type: str, check_name: str, passed: bool, score=None, detail=None):
    row = OnlineEvalResult(
        id=str(uuid.uuid4()),
        langfuse_trace_id=trace_id,
        workflow_type=workflow_type,
        check_name=check_name,
        passed="true" if passed else "false",
        score=score,
        detail=detail,
    )
    try:
        db.add(row)
        db.commit()
    except Exception as exc:
        logger.warning("[OnlineEval] Failed to persist %s/%s: %s", trace_id, check_name, exc)
        db.rollback()

    try:
        lf.create_score(
            name=f"online_eval.{check_name}",
            value=1.0 if passed else 0.0,
            trace_id=trace_id,
            data_type="BOOLEAN",
            metadata={"workflow_type": workflow_type, **(detail or {})},
        )
    except Exception as exc:
        logger.warning("[OnlineEval] Failed to push score %s/%s to Langfuse: %s", trace_id, check_name, exc)


def _run_heuristics(db, lf, trace, workflow_type: str) -> None:
    output = getattr(trace, "output", None)
    has_output = bool(output) if not isinstance(output, (dict, list)) else len(output) > 0
    _persist_and_score(db, lf, trace_id=trace.id, workflow_type=workflow_type, check_name="has_output", passed=has_output)

    latency = getattr(trace, "latency", None)
    if latency is not None:
        latency_ms = latency * 1000
        _persist_and_score(
            db, lf,
            trace_id=trace.id, workflow_type=workflow_type, check_name="latency_ok",
            passed=latency_ms <= settings.ONLINE_EVAL_LATENCY_THRESHOLD_MS,
            score=latency_ms, detail={"latency_ms": round(latency_ms, 1)},
        )

    # Coarse proxy only — the trace-level output here is whatever the root
    # span happened to set, which isn't guaranteed to be the final answer
    # (see _fetch_last_generation below for why the judge check reads
    # observations instead). Still a useful cheap signal: an unhandled
    # exception's repr reliably contains one of these markers.
    text_out = output if isinstance(output, str) else (str(output) if output else "")
    no_error_markers = not any(m in text_out.lower() for m in ("traceback", "exception", "internal server error"))
    _persist_and_score(db, lf, trace_id=trace.id, workflow_type=workflow_type, check_name="no_error_markers", passed=no_error_markers)


def _fetch_last_generation(lf, trace_id: str, since: Optional[datetime] = None):
    """The trace-level input/output (from the Trace list endpoint) reflects
    whichever observation happens to be this trace's root span — for this
    app that's usually an early guardrail/retrieval span, not the final LLM
    call. The actual prompt+answer live on the trace's GENERATION
    observation(s) instead, so the judge check reads those directly."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            resp = lf.api.observations.get_many(
                trace_id=trace_id, type="GENERATION", fields="core,io", limit=10,
                # v2 asks every request to be time-bounded
                from_start_time=since or datetime.now(timezone.utc) - timedelta(days=1),
                to_start_time=datetime.now(timezone.utc) + timedelta(minutes=5),
            )
    except Exception as exc:
        logger.warning("[OnlineEval] Failed to fetch generations for trace %s: %s", trace_id, exc)
        return None
    generations = [g for g in resp.data if g.input and g.output]
    if not generations:
        return None
    last = max(generations, key=lambda g: g.start_time)
    return TraceView(id=trace_id, output=_parse_io(last.output)), _parse_io(last.input)


def _run_groundedness_judge(db, lf, trace, workflow_type: str, since: Optional[datetime] = None) -> None:
    found = _fetch_last_generation(lf, trace.id, since)
    if found is None:
        return
    generation, gen_input = found
    prompt = gen_input.get("prompt") if isinstance(gen_input, dict) else gen_input
    output = generation.output
    if not prompt or not output:
        return

    try:
        with llmops_context(workflow_type="online_eval"):
            result = generate_json_resilient(
                _GROUNDEDNESS_PROMPT.format(prompt=str(prompt)[:4000], output=str(output)[:2000]),
                "You are a JSON-only QA auditor. Respond with strict JSON and nothing else.",
                prompt_metadata={"eval": True, "check_name": "groundedness_judge"},
            )
    except Exception as exc:
        logger.warning("[OnlineEval] groundedness_judge call failed for trace %s: %s", trace.id, exc)
        return

    passed = bool(result.get("grounded")) if isinstance(result, dict) else False
    detail = {"reason": result.get("reason")} if isinstance(result, dict) else None
    _persist_and_score(db, lf, trace_id=trace.id, workflow_type=workflow_type, check_name="groundedness_judge", passed=passed, detail=detail)


def run_online_eval_once() -> dict:
    lf = get_langfuse()
    if lf is None:
        return {"status": "skipped", "reason": "langfuse_not_configured"}

    since_dt = datetime.now(timezone.utc) - timedelta(seconds=settings.ONLINE_EVAL_LOOKBACK_SECONDS)
    db = SessionLocal()
    sampled_by_workflow: dict[str, int] = {}
    try:
        already_scored = _already_scored_trace_ids(db, since_dt)

        for workflow_type in WORKFLOW_TYPES:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    traces = _list_traces(lf, workflow_type, since_dt, datetime.now(timezone.utc))
            except Exception as exc:
                logger.warning("[OnlineEval] Failed to list traces for workflow=%s: %s", workflow_type, exc)
                continue

            candidates = [t for t in traces if t.id not in already_scored]
            sampled = [t for t in candidates if random.random() < settings.ONLINE_EVAL_SAMPLE_RATE]
            sampled_by_workflow[workflow_type] = len(sampled)

            for trace in sampled:
                try:
                    _run_heuristics(db, lf, trace, workflow_type)
                except Exception as exc:
                    logger.warning("[OnlineEval] heuristics failed for trace %s: %s", trace.id, exc)

                if workflow_type == "rag" and random.random() < settings.ONLINE_EVAL_JUDGE_SAMPLE_RATE:
                    try:
                        _run_groundedness_judge(db, lf, trace, workflow_type, since_dt)
                    except Exception as exc:
                        logger.warning("[OnlineEval] groundedness_judge errored for trace %s: %s", trace.id, exc)
    finally:
        db.close()

    return {"status": "ok", "sampled_by_workflow": sampled_by_workflow}
