import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import config, console, demo_tms, eval_api, models, worker
from app.main import app
from app.tms_client import Clock, TmsError, find_field, rows_in


@pytest.fixture
def ops(monkeypatch):
    monkeypatch.setattr(config, "DEMO_ALLOWED", True)
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "pw")
    web = TestClient(app, follow_redirects=False)
    web.post("/login", data={"username": "ops", "password": "pw"})
    return web


def test_demo_conversation_with_a_lost_answer(ops):
    form = {"reason": "CUSTOMER_NOT_REACHABLE", "language": "en", "lose_answer": "true"}
    page = ops.post("/console/test-ndr", data=form).headers["location"]
    with models.Session() as session:
        chat = session.scalar(select(models.Conversation))
    for text in ("day after tomorrow evening", "yes"):
        ops.post(f"/chat/{chat.chat_token}", data={"text": text})
    with models.Session() as session:
        write = session.scalar(select(models.TmsWrite))
        ndr = session.scalar(select(models.Ndr))
    assert (write.status, write.attempts) == ("confirmed", 2)
    assert len(demo_tms.DEMO.timelines[ndr.awb]) == 1  # booked once although the answer was lost
    assert "Demo mode" in ops.get(page).text and "simulated" in ops.get(f"/chat/{chat.chat_token}").text


def test_worker_fills_the_demo_once(ops):
    worker.poll_and_contact(Clock())
    worker.poll_and_contact(Clock())
    assert console.metrics()["Contacted"] == len(demo_tms.SAMPLES)


def test_a_real_key_hides_the_demo(ops, monkeypatch):
    worker.poll_and_contact(Clock())
    monkeypatch.setattr(config, "TMS_API_KEY", "real")
    assert not config.demo_on() and console.metrics()["Contacted"] == 0
    assert "Demo mode" not in ops.get("/console").text


def test_the_test_hooks_never_use_the_demo(ops):
    assert eval_api.make_client(demo_tms.DEMO_KEY).http is not demo_tms.DEMO_HTTP


@pytest.mark.parametrize("wrap", [
    lambda rows: {"ndrs": rows, "next_page": 2}, lambda rows: {"data": rows, "pagination": {"next_page": 2}},
    lambda rows: {"data": {"items": rows, "next_page": 2}}, lambda rows: {"meta": {"errors": [], "next_page": 2}, "results": rows}])
def test_other_answer_formats_are_understood(wrap):
    rows = [{"ndr_id": "1", "awb": "A", "items": [{"sku": "x"}]}, {"ndr_id": "2", "awb": "B"}]
    assert rows_in(wrap(rows)) == rows and find_field(wrap(rows), "next_page") == 2
    assert rows_in({"ndr": rows[0]}) == [rows[0]]


def test_missing_next_page_is_an_error_not_the_end(tms, monkeypatch):
    client = tms.client()
    monkeypatch.setattr(client, "get", lambda *a, **k: {"ndrs": []})
    with pytest.raises(TmsError):
        list(client.all_ndrs())
