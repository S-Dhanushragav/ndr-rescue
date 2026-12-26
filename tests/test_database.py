import pytest
from sqlalchemy import text

from app import models
from app.config import fix_database_url


def test_postgres_urls_get_the_driver_name():
    assert fix_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert fix_database_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert fix_database_url("sqlite:///./app.db") == "sqlite:///./app.db"


@pytest.mark.skipif(models.engine.dialect.name != "sqlite", reason="SQLite only")
def test_tests_use_sqlite_in_wal_mode():
    assert models.engine.dialect.name == "sqlite"
    with models.engine.connect() as connection:
        assert connection.execute(text("PRAGMA journal_mode")).scalar() == "wal"


def test_database_ok_is_false_when_unreachable(monkeypatch):
    broken = models.make_engine("postgresql+psycopg://u:p@127.0.0.1:1/db")
    monkeypatch.setattr(models, "engine", broken)
    assert models.database_ok() is False
