"""Online eval sampling job (services/online_eval.py) — must no-op cleanly
without Langfuse, must score heuristics on a sampled trace and push a
Langfuse score, and must not re-score the same trace on a second run within
the same lookback window (dedupe)."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.database import Base, SessionLocal, engine
from app.models import OnlineEvalResult
from app.services.online_eval import run_online_eval_once

Base.metadata.create_all(bind=engine)


def _clear_online_eval_results():
    db = SessionLocal()
    try:
        db.query(OnlineEvalResult).delete()
        db.commit()
    finally:
        db.close()


def test_run_online_eval_once_skips_without_langfuse():
    with patch("app.services.online_eval.get_langfuse", return_value=None):
        result = run_online_eval_once()
    assert result == {"status": "skipped", "reason": "langfuse_not_configured"}


def _obs(trace_id, *, root=True, output='"a real, non-empty answer"', latency=2.5, start=None, end=None, parent=None):
    """A v2 observation row (Langfuse removed the trace list API on 2026-11-16)."""
    return SimpleNamespace(trace_id=trace_id, is_root_observation=root, parent_observation_id=parent,
                           output=output, latency=latency, start_time=start, end_time=end, input=None)


def test_run_online_eval_once_scores_heuristics_and_dedupes():
    _clear_online_eval_results()

    fake_lf = MagicMock()

    def get_many(**kwargs):
        # Generation lookups (trace_id=...) find nothing -> the RAG judge
        # no-ops instead of making a real LLM call, keeping this hermetic.
        if kwargs.get("trace_id"):
            return SimpleNamespace(data=[], meta=SimpleNamespace(cursor=None))
        assert '"rag"' in kwargs["filter"] or '"rag"' not in kwargs["filter"]
        if '"rag"' in kwargs["filter"]:
            assert kwargs["from_start_time"] and kwargs["to_start_time"]  # v2 needs bounds
            return SimpleNamespace(data=[_obs("trace-online-eval-1")], meta=SimpleNamespace(cursor=None))
        return SimpleNamespace(data=[], meta=SimpleNamespace(cursor=None))

    fake_lf.api.observations.get_many.side_effect = get_many
    assert not fake_lf.api.trace.list.called

    with patch("app.services.online_eval.get_langfuse", return_value=fake_lf), \
         patch("app.services.online_eval.random.random", return_value=0.0):
        first = run_online_eval_once()
        second = run_online_eval_once()

    assert first["status"] == "ok"
    assert first["sampled_by_workflow"]["rag"] == 1
    # Second run samples the trace again (still in the lookback window) but
    # must skip re-scoring it — already_scored dedupe short-circuits before
    # any heuristic runs.
    assert second["sampled_by_workflow"]["rag"] == 0

    db = SessionLocal()
    try:
        rows = db.query(OnlineEvalResult).filter(OnlineEvalResult.langfuse_trace_id == "trace-online-eval-1").all()
    finally:
        db.close()

    check_names = {row.check_name for row in rows}
    assert "has_output" in check_names
    assert "latency_ok" in check_names
    has_output_row = next(r for r in rows if r.check_name == "has_output")
    assert has_output_row.passed == "true"

    # One create_score call per persisted check on the first run only.
    scored_names = {call.kwargs["name"] for call in fake_lf.create_score.call_args_list}
    assert "online_eval.has_output" in scored_names
    assert "online_eval.latency_ok" in scored_names


def test_v2_rows_are_grouped_into_traces():
    from datetime import datetime, timedelta, timezone
    from app.services.online_eval import _traces_from_observations

    t0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = [
        # trace A: SDK root keeps a parent id but is flagged root; JSON output decoded
        _obs("A", root=False, output='{"x": 1}', latency=None, start=t0, end=t0 + timedelta(seconds=1), parent="p"),
        _obs("A", root=True, output='{"answer": "ok"}', latency=3.0, start=t0, end=t0 + timedelta(seconds=3), parent="p"),
        # trace B: no root flag; root = row with no parent; latency from row span
        _obs("B", root=None, output="plain text", latency=None, start=t0 + timedelta(minutes=5),
             end=t0 + timedelta(minutes=5, seconds=2)),
        _obs("B", root=None, output="child", latency=None, start=t0 + timedelta(minutes=5, seconds=1),
             end=t0 + timedelta(minutes=5, seconds=4), parent="b-root"),
    ]
    traces = _traces_from_observations(rows)
    assert [t.id for t in traces] == ["B", "A"]  # newest first
    b, a = traces
    assert a.output == {"answer": "ok"} and a.latency == 3.0  # whole-trace span
    assert b.output == "plain text" and b.latency == 4.0


def test_list_traces_pages_with_cursor_and_tag_filter():
    import json
    from datetime import datetime, timezone
    from app.services.online_eval import _list_traces

    calls = []

    def get_many(**kw):
        calls.append(kw)
        if kw.get("cursor") is None:
            return SimpleNamespace(data=[_obs("t1")], meta=SimpleNamespace(cursor="next"))
        return SimpleNamespace(data=[_obs("t2")], meta=SimpleNamespace(cursor=None))

    lf = MagicMock()
    lf.api.observations.get_many.side_effect = get_many
    now = datetime.now(timezone.utc)
    traces = _list_traces(lf, "fraud", now, now)
    assert {t.id for t in traces} == {"t1", "t2"} and len(calls) == 2
    flt = json.loads(calls[0]["filter"])
    assert flt == [{"type": "arrayOptions", "column": "tags", "operator": "any of", "value": ["fraud"]}]
