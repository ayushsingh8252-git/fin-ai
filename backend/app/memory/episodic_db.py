"""Storage for episodic memory (app/memory/episodic_models.py).

Preferred store: a separate Postgres database (EPISODIC_DATABASE_URL), because
episodic memory is high-write session history, not the policy/rules corpus.

Fallback store: the app's main database. Before this fallback existed, a
deployment without that Postgres (the Sydney EC2 box runs on local SQLite)
silently skipped every episodic write, so no interview history was ever
kept. Now writes go to Postgres when it is reachable and to the main DB
otherwise, and reads merge both, so nothing is lost whichever store was up
when a session ended.

Set EPISODIC_DATABASE_URL to an empty string to use the main DB only (no
connection attempt at all).
"""
import time

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from ..config import settings

EpisodicBase = declarative_base()

_engine = None
_SessionLocal = None
_available = False
_last_check_at = 0.0
# A failed Postgres probe costs up to connect_timeout seconds on a request
# path, so don't retry it often when the fallback is serving.
RETRY_COOLDOWN_SECONDS = 300
_main_table_ready = False


def _init_engine():
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(settings.EPISODIC_DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 3})
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    return _engine


def postgres_available() -> bool:
    """Cheap reachability check for the dedicated Postgres store. A confirmed-up
    result is cached for the process lifetime (pool_pre_ping handles later
    drops per-connection); a failure is retried after RETRY_COOLDOWN_SECONDS."""
    global _available, _last_check_at
    if not (settings.EPISODIC_DATABASE_URL or "").strip():
        return False
    if _available:
        return True
    if _last_check_at and (time.monotonic() - _last_check_at) <= RETRY_COOLDOWN_SECONDS:
        return False

    _last_check_at = time.monotonic()
    try:
        engine = _init_engine()
        with engine.connect():
            pass
        from . import episodic_models  # noqa: F401 — ensure models are registered before create_all

        EpisodicBase.metadata.create_all(bind=engine)
        _available = True
    except Exception as e:
        print(f"[Episodic Memory Warning]: Postgres unavailable, using the main database instead. ({type(e).__name__})")
        _available = False
    return _available


def _main_session():
    """A session on the app's main DB with the episodic table created."""
    global _main_table_ready
    from ..database import SessionLocal, engine

    if not _main_table_ready:
        from . import episodic_models  # noqa: F401

        EpisodicBase.metadata.create_all(bind=engine)
        _main_table_ready = True
    return SessionLocal()


def episodic_db_available() -> bool:
    """True when episodic memory can be stored anywhere. Since the main DB
    fallback exists this is True unless even the main DB is down."""
    if postgres_available():
        return True
    try:
        _main_session().close()
        return True
    except Exception as e:
        print(f"[Episodic Memory Error]: no store available ({type(e).__name__})")
        return False


def episodic_backend() -> str:
    """Which store new episodes are written to: "postgres" or "main_db"."""
    return "postgres" if postgres_available() else "main_db"


def get_episodic_session():
    """The session new episodes are written to."""
    if postgres_available():
        _init_engine()
        return _SessionLocal()
    return _main_session()


def get_read_sessions() -> list:
    """Every store that may hold episodes: the main DB, plus Postgres when
    reachable. Callers must close each session."""
    sessions = []
    try:
        sessions.append(_main_session())
    except Exception as e:
        print(f"[Episodic Memory Error]: main DB read unavailable ({type(e).__name__})")
    if postgres_available():
        _init_engine()
        sessions.append(_SessionLocal())
    return sessions
