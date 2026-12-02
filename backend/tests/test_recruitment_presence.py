"""Recruitment "Active Users Now" presence (services/presence.py +
api/recruitment_analytics.py's /presence/* routes).

Two layers, tested separately:
  * services/presence.py itself, against a small in-process fake Redis
    (no real Redis needed to run these tests, same as how cache.py's
    behavior isn't exercised against a live Redis elsewhere in this suite).
  * the two API routes, against the same throwaway-SQLite `api` fixture
    pattern test_recruitment_analytics.py already uses, with
    services.presence monkeypatched so these stay unit tests of the
    routing/RBAC, not integration tests of Redis.
"""
import time
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import models
from app.api import deps
from app.database import get_db
from app.main import app
from app.models import User, HR_ADMIN, RECRUITER, HIRING_MANAGER, INTERVIEWER
from app.services import presence


# ── A minimal fake Redis: just enough of the sorted-set API presence.py uses ──

class FakeRedisZSet:
    def __init__(self):
        self._scores: dict[str, float] = {}

    def zadd(self, key, mapping):
        assert key == presence.PRESENCE_KEY
        self._scores.update(mapping)

    def zremrangebyscore(self, key, min_, max_):
        assert key == presence.PRESENCE_KEY
        cutoff = float(max_)
        self._scores = {m: s for m, s in self._scores.items() if not (s <= cutoff)}

    def zcard(self, key):
        assert key == presence.PRESENCE_KEY
        return len(self._scores)


class ExplodingRedis:
    """Simulates Redis being unreachable mid-call."""

    def zadd(self, *a, **k):
        raise ConnectionError("redis unreachable")

    def zremrangebyscore(self, *a, **k):
        raise ConnectionError("redis unreachable")

    def zcard(self, *a, **k):
        raise ConnectionError("redis unreachable")


# ── services/presence.py ────────────────────────────────────────────────

def test_new_user_is_recorded_and_counted(monkeypatch):
    fake = FakeRedisZSet()
    monkeypatch.setattr(presence, "get_redis_client", lambda: fake)

    presence.record_recruitment_presence("user-1", now=1000.0)
    result = presence.get_active_recruitment_user_count(window_seconds=90, now=1010.0)

    assert result == {"has_data": True, "active_users": 1, "window_seconds": 90}


def test_existing_users_timestamp_is_updated_not_duplicated(monkeypatch):
    fake = FakeRedisZSet()
    monkeypatch.setattr(presence, "get_redis_client", lambda: fake)

    presence.record_recruitment_presence("user-1", now=1000.0)
    presence.record_recruitment_presence("user-1", now=1050.0)  # same user, later heartbeat

    # Still fresh 40s later relative to the *second* heartbeat.
    result = presence.get_active_recruitment_user_count(window_seconds=90, now=1090.0)
    assert result["active_users"] == 1


def test_multiple_distinct_users_are_counted(monkeypatch):
    fake = FakeRedisZSet()
    monkeypatch.setattr(presence, "get_redis_client", lambda: fake)

    presence.record_recruitment_presence("user-1", now=1000.0)
    presence.record_recruitment_presence("user-2", now=1005.0)
    presence.record_recruitment_presence("user-3", now=1010.0)

    result = presence.get_active_recruitment_user_count(window_seconds=90, now=1010.0)
    assert result["active_users"] == 3


def test_expired_heartbeats_are_evicted_and_not_counted(monkeypatch):
    fake = FakeRedisZSet()
    monkeypatch.setattr(presence, "get_redis_client", lambda: fake)

    presence.record_recruitment_presence("stale-user", now=1000.0)
    presence.record_recruitment_presence("fresh-user", now=1080.0)

    # 100s after the stale heartbeat, only 20s after the fresh one, window=90.
    result = presence.get_active_recruitment_user_count(window_seconds=90, now=1100.0)
    assert result["active_users"] == 1
    # The eviction is real (ZREMRANGEBYSCORE), not just filtered at read time.
    assert "stale-user" not in fake._scores
    assert "fresh-user" in fake._scores


def test_redis_unavailable_does_not_crash_and_reports_no_data(monkeypatch):
    monkeypatch.setattr(presence, "get_redis_client", lambda: None)

    # record_* must be a silent no-op.
    presence.record_recruitment_presence("user-1")

    result = presence.get_active_recruitment_user_count(window_seconds=90)
    assert result == {"has_data": False, "active_users": None, "window_seconds": 90}


def test_redis_error_mid_call_does_not_crash_and_reports_no_data(monkeypatch):
    monkeypatch.setattr(presence, "get_redis_client", lambda: ExplodingRedis())

    presence.record_recruitment_presence("user-1")  # must not raise

    result = presence.get_active_recruitment_user_count(window_seconds=90)
    assert result["has_data"] is False
    assert result["active_users"] is None


def test_active_now_never_returns_a_fabricated_zero_when_redis_is_down(monkeypatch):
    """The failure-mode contract this whole feature exists to protect:
    Redis down must read as "unavailable", never as "0 people online"."""
    monkeypatch.setattr(presence, "get_redis_client", lambda: None)
    result = presence.get_active_recruitment_user_count()
    assert result["active_users"] != 0
    assert result["active_users"] is None
    assert result["has_data"] is False


def test_count_response_exposes_no_user_identifiers(monkeypatch):
    fake = FakeRedisZSet()
    monkeypatch.setattr(presence, "get_redis_client", lambda: fake)
    presence.record_recruitment_presence("very-identifying-user-id", now=time.time())

    result = presence.get_active_recruitment_user_count()
    assert set(result.keys()) == {"has_data", "active_users", "window_seconds"}
    assert "very-identifying-user-id" not in str(result)


# ── API routes ───────────────────────────────────────────────────────────

@pytest.fixture()
def SessionFactory(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'presence.db'}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture()
def db(SessionFactory):
    session = SessionFactory()
    yield session
    session.close()


def make_user(db, role, name=None):
    u = User(id=str(uuid.uuid4()), email=f"{role}-{uuid.uuid4().hex[:6]}@example.com", name=name or role, role=role)
    db.add(u)
    db.commit()
    return u


@pytest.fixture()
def api(SessionFactory):
    who = {"user": None}

    def _db():
        s = SessionFactory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[deps.get_current_user] = lambda: who["user"]
    client = TestClient(app)

    def as_user(user):
        who["user"] = user
        return client

    yield SimpleNamespace(client=client, as_user=as_user)
    app.dependency_overrides.clear()


def test_unauthenticated_heartbeat_is_401(SessionFactory, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    def _db():
        s = SessionFactory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides.pop(deps.get_current_user, None)
    client = TestClient(app)
    try:
        resp = client.post("/api/v1/recruitment/analytics/presence/heartbeat")
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("role", [HR_ADMIN, RECRUITER, HIRING_MANAGER, INTERVIEWER])
def test_authenticated_heartbeat_succeeds_for_every_recruitment_role(api, db, role, monkeypatch):
    """Every role that can use Recruitment at all (including interviewer,
    who is locked out of the analytics dashboard itself) can still be
    counted as present — presence != permission to view analytics."""
    recorded = {}
    monkeypatch.setattr(presence, "record_recruitment_presence", lambda user_id: recorded.setdefault("id", user_id))

    user = make_user(db, role)
    client = api.as_user(user)
    resp = client.post("/api/v1/recruitment/analytics/presence/heartbeat")

    assert resp.status_code == 200
    assert resp.json() == {"success": True}
    assert recorded["id"] == user.id


@pytest.mark.parametrize("role", [HR_ADMIN, RECRUITER, HIRING_MANAGER])
def test_active_now_requires_analytics_permission_and_returns_count(api, db, role, monkeypatch):
    monkeypatch.setattr(
        presence, "get_active_recruitment_user_count",
        lambda: {"has_data": True, "active_users": 4, "window_seconds": 90},
    )
    user = make_user(db, role)
    client = api.as_user(user)
    resp = client.get("/api/v1/recruitment/analytics/active-now")

    assert resp.status_code == 200
    assert resp.json() == {"has_data": True, "active_users": 4, "window_seconds": 90}


def test_interviewer_is_forbidden_from_active_now(api, db):
    user = make_user(db, INTERVIEWER)
    client = api.as_user(user)
    resp = client.get("/api/v1/recruitment/analytics/active-now")
    assert resp.status_code == 403


def test_active_now_reports_unavailable_when_presence_layer_reports_no_data(api, db, monkeypatch):
    monkeypatch.setattr(
        presence, "get_active_recruitment_user_count",
        lambda: {"has_data": False, "active_users": None, "window_seconds": 90},
    )
    user = make_user(db, HR_ADMIN)
    client = api.as_user(user)
    resp = client.get("/api/v1/recruitment/analytics/active-now")

    assert resp.status_code == 200
    body = resp.json()
    assert body["has_data"] is False
    assert body["active_users"] is None
