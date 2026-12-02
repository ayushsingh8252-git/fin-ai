"""The suite must never point at a remote database by accident (see conftest.py)."""
from app.database import engine


def test_suite_runs_on_local_sqlite():
    assert engine.url.get_backend_name() == "sqlite"
