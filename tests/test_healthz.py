from fastapi.testclient import TestClient

from sqlalchemy import select

from app.main import app
from app.models import Event, Session

client = TestClient(app)


def test_healthz_shows_short_commit(monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "0123456789abcdef")
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "commit": "0123456", "db": True}


def test_healthz_without_render(monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    assert client.get("/healthz").json() == {"ok": True, "commit": "local", "db": True}


def test_startup_creates_tables_and_records_the_start():
    with TestClient(app) as started:
        assert started.get("/healthz").json()["db"] is True
    with Session() as session:
        assert session.scalar(select(Event).where(Event.kind == "app_started"))
