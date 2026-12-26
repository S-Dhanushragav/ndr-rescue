from fastapi.testclient import TestClient

from sqlalchemy import select

from app.main import app
from app.models import Event, Session

client = TestClient(app)


def test_healthz_shows_short_commit(monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "0123456789abcdef")
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["commit"] == "0123456" and response.json()["db"] is True


def test_healthz_without_render(monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    assert client.get("/healthz").json()["commit"] == "local"


def test_startup_creates_tables_and_records_the_start():
    with TestClient(app) as started:
        assert started.get("/healthz").json()["db"] is True
    with Session() as session:
        assert session.scalar(select(Event).where(Event.kind == "app_started"))


def test_missing_settings_shows_names_and_never_values(monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "hidden-value")
    monkeypatch.delenv("CONSOLE_PASSWORD", raising=False)
    answer = client.get("/healthz")
    assert "CONSOLE_PASSWORD" in answer.json()["missing_settings"]
    assert "WEBHOOK_SECRET" not in answer.json()["missing_settings"] and "hidden-value" not in answer.text


def test_ping_never_uses_the_database(monkeypatch):
    def no_database(*args, **kwargs):
        raise AssertionError("ping used the database")
    monkeypatch.setattr("app.models.engine.connect", no_database)
    assert client.get("/ping").json() == {"ok": True}
    assert client.head("/ping").status_code == 200  # some pingers send HEAD
