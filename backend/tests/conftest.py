"""Test-suite safety net — loaded by pytest before any test module imports app.*.

The developer .env sets DATABASE_URL to the real (production) Neon Postgres
database, and pydantic-settings reads .env, so without this every
`pytest` run wrote test users, feedback events, recruitment rows, etc. into
production. An environment variable beats .env in pydantic-settings, so the
suite now always runs against a throwaway SQLite file, recreated each run.

To deliberately test against another database, set TEST_DATABASE_URL.
"""
import os
import tempfile

_TEST_DB = os.path.join(tempfile.gettempdir(), "fin_ai_pytest.db")

if "TEST_DATABASE_URL" in os.environ:
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(_TEST_DB + suffix)
        except FileNotFoundError:
            pass
        except PermissionError:
            pass  # a previous run still holds it open; reusing is fine
    os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB}"
