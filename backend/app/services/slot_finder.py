"""Open interview slots (roadmap #16).

free_slots() is pure: given each attendee's busy intervals it returns the
windows where everyone is free, inside working hours, on weekdays.

find_open_slots() asks Google Calendar's free/busy API (through the existing
google_calendar MCP connector) for the attendees' busy times. If Google is
not connected or the token has expired, it returns status "not_connected"
with the reason; it never proposes times it could not check.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

Interval = Tuple[datetime, datetime]


def _parse(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _merge(intervals: Iterable[Interval]) -> List[Interval]:
    out: List[Interval] = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def free_slots(busy: Iterable[Interval], window_start: datetime, window_end: datetime, duration_minutes: int = 45,
               work_start_hour: int = 9, work_end_hour: int = 18, tz_offset_minutes: int = 0,
               step_minutes: int = 30, max_slots: int = 10) -> List[Dict[str, str]]:
    """Slots of `duration_minutes`, starting on a `step_minutes` grid, that
    overlap no busy interval. Working hours and weekdays are judged in the
    attendees' local time (UTC + tz_offset_minutes)."""
    local = timezone(timedelta(minutes=tz_offset_minutes))
    busy_m = _merge(busy)
    dur = timedelta(minutes=duration_minutes)
    step = timedelta(minutes=step_minutes)
    # first grid point at or after window_start, aligned in local time
    t = window_start.astimezone(local)
    mins = t.hour * 60 + t.minute
    pad = (-mins) % step_minutes
    t = (t + timedelta(minutes=pad)).replace(second=0, microsecond=0)
    out: List[Dict[str, str]] = []
    bi = 0
    while t + dur <= window_end and len(out) < max_slots:
        end = t + dur
        day_start = t.replace(hour=work_start_hour, minute=0)
        day_end = t.replace(hour=work_end_hour, minute=0)
        if t.weekday() >= 5 or t < day_start or end > day_end:
            t += step
            continue
        while bi < len(busy_m) and busy_m[bi][1] <= t:
            bi += 1
        clash = any(s < end and e > t for s, e in busy_m[bi:bi + 50])
        if not clash:
            out.append({"start": t.astimezone(timezone.utc).isoformat(), "end": end.astimezone(timezone.utc).isoformat()})
        t += step
    return out


def find_open_slots(attendee_emails: List[str], days: int = 5, duration_minutes: int = 45,
                    tz_offset_minutes: int = 0, now: Optional[datetime] = None,
                    work_start_hour: int = 9, work_end_hour: int = 18) -> Dict[str, Any]:
    from ..agent_tools import registry
    from ..agent_tools.registry import MCPToolError

    now = now or datetime.now(timezone.utc)
    window_start = now + timedelta(hours=2)
    window_end = now + timedelta(days=days)
    calendar_ids = [e.strip() for e in attendee_emails if e and e.strip()] or ["primary"]
    try:
        registry.ensure_bootstrapped()
        res = registry.call_tool("google_calendar", "check_availability", {
            "time_min_iso": window_start.isoformat(), "time_max_iso": window_end.isoformat(),
            "calendar_ids": calendar_ids,
        })
    except MCPToolError as e:
        return {"status": "not_connected", "reason": str(e), "slots": []}
    except Exception as e:
        return {"status": "error", "reason": f"{type(e).__name__}: {e}", "slots": []}

    calendars = (res or {}).get("calendars") or {}
    busy: List[Interval] = []
    unchecked = []
    for cid in calendar_ids:
        info = calendars.get(cid)
        if info is None or info.get("errors"):
            unchecked.append(cid)  # e.g. not shared with us: we cannot vouch for this person
            continue
        busy += [(_parse(b["start"]), _parse(b["end"])) for b in info.get("busy", []) if b.get("start") and b.get("end")]
    slots = free_slots(busy, window_start, window_end, duration_minutes, work_start_hour, work_end_hour,
                       tz_offset_minutes)
    return {"status": "ok" if not unchecked else "partial", "slots": slots,
            "checked": [c for c in calendar_ids if c not in unchecked], "unchecked": unchecked,
            "note": ("These calendars could not be read, so their owners may be busy: " + ", ".join(unchecked))
                    if unchecked else None}
