"""
Shared pytest fixtures.

`isolated_db` — the correct way to give a test its own throwaway database.

`marketpulse.config.settings` is loaded once, at import time, from `.env`
(pydantic-settings reads the environment exactly once when the `Settings()`
instance is constructed in `config.py`). `marketpulse.db.engine.engine` is then
built once from that fixed `settings.database_url` when `db.engine` is first
imported. Because of this, `monkeypatch.setenv("DATABASE_URL", ...)` — the
pattern used by the pre-existing `tests/integration/test_db_smoke.py` — does
NOT change which database a test actually talks to: it sets an environment
variable that nothing reads again after startup. Every test that used that
pattern was silently sharing and mutating the real `./marketpulse.db` dev
database on every run, including across parallel/repeated test runs, which is
exactly the kind of "looks isolated but isn't" bug Phase 11 exists to catch.

`repository.py` additionally imports `engine` *by value*
(`from marketpulse.db.engine import get_session, engine`), so
`marketpulse.db.repository.engine` is a second, independent name binding to the
same original engine object. Patching `marketpulse.db.engine.engine` alone
does not affect calls made through `marketpulse.db.repository.engine`
(e.g. every `pd.read_sql(..., con=engine)` call in that module).

This fixture patches every module-level binding that matters — `db.engine.engine`,
`db.engine.SessionLocal`, and `db.repository.engine` — to a fresh
`sqlite:///<tmp_path>/test.db` engine, and creates the schema on it. It is
function-scoped, so each test gets a clean, empty database with no risk of
colliding with another test's rows or with the real dev database.
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    import marketpulse.db.engine as db_engine_module
    import marketpulse.db.repository as db_repository_module
    from marketpulse.db.models import Base

    test_db_path = tmp_path / "isolated_test.db"
    test_engine = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False},
    )
    test_session_local = sessionmaker(bind=test_engine, expire_on_commit=False)

    monkeypatch.setattr(db_engine_module, "engine", test_engine)
    monkeypatch.setattr(db_engine_module, "SessionLocal", test_session_local)
    monkeypatch.setattr(db_repository_module, "engine", test_engine)

    Base.metadata.create_all(bind=test_engine)

    yield test_engine

    test_engine.dispose()
