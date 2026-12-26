import os
import tempfile
from urllib.parse import urlsplit

# Set before the app is imported, so tests can never touch the live database.
# TEST_DATABASE_URL lets us run the same tests on a local Postgres.
test_url = os.getenv("TEST_DATABASE_URL", "")
if test_url and urlsplit(test_url).hostname not in ("localhost", "127.0.0.1"):
    raise SystemExit("TEST_DATABASE_URL must be a local database. The tests empty every table.")
os.environ["DATABASE_URL"] = test_url or (
    "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["SECRET_KEY"] = "test-secret"
os.environ["TMS_BASE_URL"] = "https://fake-tms.test"
os.environ.update(TMS_API_KEY="", WEBHOOK_SECRET="", CONSOLE_PASSWORD="", POLLER_ENABLED="false", DEMO_MODE="false")  # nothing from .env

import pytest

from app import models
from tests.fake_tms import FakeClock, FakeTms


@pytest.fixture(scope="session", autouse=True)
def tables():
    models.create_tables()


@pytest.fixture(autouse=True)
def empty_database(tables):
    with models.engine.begin() as connection:
        for table in reversed(models.Base.metadata.sorted_tables):
            connection.execute(table.delete())


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def tms(clock):
    return FakeTms(clock)


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
