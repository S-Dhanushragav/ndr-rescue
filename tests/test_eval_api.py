import pytest
from fastapi.testclient import TestClient

from app import eval_api, models
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def hooks(monkeypatch, tms):
    monkeypatch.setenv("EVAL_HOOKS_ENABLED", "true")
    monkeypatch.setattr(eval_api, "make_client", tms.client)


def start(awb, key="key-a"):
    return client.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": key})


def test_full_conversation(tms):
    awb = tms.add_ndr()["awb"]
    first = start(awb).json()
    assert set(first) == {"conversation_id", "messages"} and set(first["messages"][0]) == {"text"}
    url = f"/api/eval/conversations/{first['conversation_id']}/messages"
    assert len(client.post(url, json={"text": "tomorrow evening"}).json()["messages"]) == 1
    client.post(url, json={"text": "yes"})
    assert len(tms.done_actions("reattempt")) == 1  # finished before the answer came back
    assert {request[1] for request in tms.requests} == {"key-a"}


def test_same_awb_returns_the_same_conversation(tms):
    awb = tms.add_ndr()["awb"]
    assert start(awb).json() == start(awb).json()


def test_silent_after_stop(tms):
    first = start(tms.add_ndr()["awb"]).json()
    url = f"/api/eval/conversations/{first['conversation_id']}/messages"
    assert client.post(url, json={"text": "STOP"}).json()["messages"]
    assert client.post(url, json={"text": "yes"}).json() == {"messages": []}


def test_errors(tms, monkeypatch):
    awb = tms.add_ndr()["awb"]
    assert start("unknown").status_code == 404
    assert client.post("/api/eval/conversations/nope/messages", json={"text": "hi"}).status_code == 404
    assert start("", "").status_code == 422
    tms.fail("/v1/ndr", "500_before", times=9)
    assert start(awb).status_code == 503
    monkeypatch.setenv("EVAL_HOOKS_ENABLED", "false")
    assert start(awb).status_code == 404


def test_key_is_not_stored_in_plain_text(tms):
    start(tms.add_ndr("very-secret-key")["awb"], "very-secret-key")
    with models.Session() as session:
        tenant = session.scalars(models.select(models.Tenant)).one()
    assert "very-secret-key" not in tenant.key_encrypted and tenant.is_eval
