"""Runs an Interview Ready report and streams its sections as they finish.

Order (independent work in parallel, as the plan specified):
  stage 1: JD keywords │ company intel (G) │ interview questions (C) │ HR contacts (B)
  stage 2 (needs keywords): resume review (F) │ tailored resume (A) │ resources (D)
  stage 3 (needs keywords + company intel): outreach messages (E)

The run is an asyncio task owned by this module, NOT by the HTTP request, so
a visitor closing the tab doesn't cancel half-finished LLM work; each section
is saved to the DB the moment it's ready. Any number of stream requests can
follow the same run. If the process restarts mid-run, the next stream request
simply recomputes the sections that aren't saved yet.

Single-process registry (same constraint as services/interview_live.py).
"""
import asyncio
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from fastapi.concurrency import run_in_threadpool

from ...database import SessionLocal
from ... import models
from . import text_match as tm
from .contacts import hr_contacts
from .outreach import outreach
from .research import company_intel, interview_questions, learning_resources
from .review import ReportInput, jd_keywords, resume_review
from .tailor import tailor_resume

SECTION_ORDER = [
    "keywords", "resume_review", "tailored_resume", "hr_contacts", "outreach",
    "interview_questions", "resources", "company_intel",
]
SECTION_TIMEOUT_S = 150


@dataclass
class RunState:
    sections: Dict[str, Any] = field(default_factory=dict)
    done: bool = False
    event: asyncio.Event = field(default_factory=asyncio.Event)

    def publish(self, name: str, payload: Any) -> None:
        self.sections[name] = payload
        self._notify()

    def finish(self) -> None:
        self.done = True
        self._notify()

    def _notify(self) -> None:
        old, self.event = self.event, asyncio.Event()
        old.set()


_RUNS: Dict[str, RunState] = {}


def _input(report: models.StudentReport) -> ReportInput:
    return ReportInput(
        role_title=report.role_title, jd_text=report.jd_text, resume_text=report.resume_text,
        company_name=report.company_name or "", company_url=report.company_url or "",
    )


# Sections finish concurrently and each save is read-modify-write of one JSON
# column — without this lock, two sections saving at the same moment each
# write back the dict they read, silently dropping the other's section. Also
# serialises version numbering. A process-wide lock is enough because runs
# are single-process (see module docstring).
_WRITE_LOCK = threading.Lock()


def save_section(report_id: str, name: str, payload: Any) -> None:
    with _WRITE_LOCK:
        db = SessionLocal()
        try:
            report = db.get(models.StudentReport, report_id)
            if report is None:
                return
            report.sections = {**(report.sections or {}), name: payload}  # reassign: JSON columns don't track mutation
            db.commit()
        finally:
            db.close()


def save_resume_version(report_id: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Stores a tailored resume as the next version; returns the section payload."""
    with _WRITE_LOCK:
        return _save_resume_version_locked(report_id, result)


def _save_resume_version_locked(report_id: str, result: Dict[str, Any]) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        existing = [v for (v,) in db.query(models.StudentResumeVersion.version).filter(
            models.StudentResumeVersion.report_id == report_id)]
        version = max(existing, default=0) + 1
        db.add(models.StudentResumeVersion(id=str(uuid.uuid4()), report_id=report_id, version=version, content=result))
        db.commit()
        return {**result, "version": version, "versions": sorted(existing + [version])}
    finally:
        db.close()


def _set_status(report_id: str, status: str) -> None:
    db = SessionLocal()
    try:
        report = db.get(models.StudentReport, report_id)
        if report is not None:
            report.status = status
            db.commit()
    finally:
        db.close()


async def _guard(name: str, fn: Callable[[], Awaitable[Any]]) -> Any:
    try:
        return await asyncio.wait_for(fn(), timeout=SECTION_TIMEOUT_S)
    except asyncio.TimeoutError:
        print(f"[Students pipeline] section {name} timed out")
        return {"error": "This section took too long. Try regenerating the report later."}
    except Exception as e:
        print(f"[Students pipeline] section {name} failed: {type(e).__name__}: {e}")
        return {"error": "This section couldn't be generated right now."}


async def _run(report_id: str, state: RunState) -> None:
    db = SessionLocal()
    try:
        report = db.get(models.StudentReport, report_id)
        if report is None:
            state.finish()
            return
        inp = _input(report)
        saved = dict(report.sections or {})
    finally:
        db.close()

    for name, payload in saved.items():
        state.sections[name] = payload
    _set_status(report_id, "running")

    async def emit(name: str, coro_fn: Callable[[], Awaitable[Any]]) -> Any:
        if name in saved:
            return saved[name]
        payload = await _guard(name, coro_fn)
        await run_in_threadpool(save_section, report_id, name, payload)
        state.publish(name, payload)
        return payload

    async def keywords_section():
        kw = await run_in_threadpool(jd_keywords, inp)
        cov_must = tm.keyword_coverage(inp.resume_text, kw["must_have"])
        cov_nice = tm.keyword_coverage(inp.resume_text, kw["nice_to_have"])
        return {**kw, "coverage": {"must_have": cov_must, "nice_to_have": cov_nice}}

    async def tailored_section(kw):
        result = await run_in_threadpool(tailor_resume, inp, kw)
        return await run_in_threadpool(save_resume_version, report_id, result)

    async def resources_section(kw):
        cov = kw.get("coverage", {})
        return await run_in_threadpool(
            learning_resources, inp,
            (cov.get("must_have") or {}).get("missing", []), (cov.get("nice_to_have") or {}).get("missing", []),
        )

    # Shared stage-1 results: several later sections await the same task.
    kw_task = asyncio.ensure_future(emit("keywords", keywords_section))
    company_task = asyncio.ensure_future(emit("company_intel", lambda: run_in_threadpool(company_intel, inp)))

    async def keywords_value() -> Dict[str, Any]:
        kw = await kw_task
        if not isinstance(kw, dict) or "error" in kw:
            return {"must_have": [], "nice_to_have": [], "coverage": {}}
        return kw

    async def stage2():
        kw = await keywords_value()
        await asyncio.gather(
            emit("resume_review", lambda: run_in_threadpool(resume_review, inp, kw)),
            emit("tailored_resume", lambda: tailored_section(kw)),
            emit("resources", lambda: resources_section(kw)),
        )

    async def outreach_stage():
        kw = await keywords_value()
        company = await company_task
        company = company if isinstance(company, dict) and "error" not in company else None
        await emit("outreach", lambda: run_in_threadpool(outreach, inp, kw, company))

    try:
        await asyncio.gather(
            kw_task,
            company_task,
            stage2(),
            outreach_stage(),
            emit("interview_questions", lambda: run_in_threadpool(interview_questions, inp)),
            emit("hr_contacts", lambda: run_in_threadpool(hr_contacts, inp)),
        )
        _set_status(report_id, "complete")
    except Exception as e:  # defensive: _guard already isolates sections
        print(f"[Students pipeline] run {report_id} crashed: {type(e).__name__}: {e}")
        _set_status(report_id, "failed")
    finally:
        state.finish()
        _RUNS.pop(report_id, None)


def ensure_run(report_id: str, status: str, saved_sections: Optional[Dict[str, Any]]) -> RunState:
    """The live run for this report, starting one if needed. A finished
    report gets a pre-completed state that just replays saved sections."""
    state = _RUNS.get(report_id)
    if state is not None:
        return state
    state = RunState(sections=dict(saved_sections or {}))
    if status == "complete" and all(s in state.sections for s in SECTION_ORDER):
        state.done = True
        return state
    _RUNS[report_id] = state
    asyncio.get_running_loop().create_task(_run(report_id, state))
    return state


async def follow(state: RunState, keepalive_s: float = 15.0):
    """Async generator of ("section", name, payload) / ("keepalive",) / ("done",)."""
    sent: set = set()
    while True:
        event = state.event  # grab before reading, so no update is missed
        for name in [n for n in SECTION_ORDER if n in state.sections] + [n for n in state.sections if n not in SECTION_ORDER]:
            if name not in sent:
                sent.add(name)
                yield ("section", name, state.sections[name])
        if state.done:
            yield ("done",)
            return
        try:
            await asyncio.wait_for(event.wait(), timeout=keepalive_s)
        except asyncio.TimeoutError:
            yield ("keepalive",)


def missing_sections(sections: Dict[str, Any]) -> List[str]:
    return [s for s in SECTION_ORDER if s not in (sections or {})]
