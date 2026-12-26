import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import agent, config, console, models, webhook, worker
from app.main import app
from app.models import Conversation, Event, Message, Session
from tests.helpers import Chat

HOURS = 3600


def agent_messages(chat):
    with Session() as session:
        return session.scalars(select(Message.text).where(Message.conversation_id == chat.id, Message.sender == "agent")).all()


def run_for(tms, hours):
    for _ in range(hours * 4):
        tms.clock.sleep(HOURS / 4)
        worker.remind_and_hand_over(tms.clock)


def test_one_reminder_then_ops(tms):
    chat = Chat(tms)
    run_for(tms, 1)
    assert len(agent_messages(chat)) == 1
    run_for(tms, 2)
    assert len(agent_messages(chat)) == 2 and chat.state == "collecting"
    run_for(tms, 30)
    assert len(agent_messages(chat)) == 2 and chat.state == "handed_to_ops"


def test_never_two_reminders_even_after_a_reply(tms):
    chat = Chat(tms)
    run_for(tms, 3)
    chat.say("tomorrow")
    run_for(tms, 30)
    assert len([t for t in agent_messages(chat) if "reminder" in t.lower()]) == 1
    assert chat.state == "handed_to_ops"


def test_no_reminder_after_stop_takeover_or_booking(tms):
    stopped, taken, booked = Chat(tms), Chat(tms), Chat(tms)
    stopped.say("STOP")
    agent.set_takeover(taken.id, True, tms.clock)
    booked.say("tomorrow evening", "yes")
    run_for(tms, 30)
    for chat in (stopped, taken, booked):
        assert not any("reminder" in text.lower() for text in agent_messages(chat))


def test_a_reply_restarts_the_waiting_time(tms):
    chat = Chat(tms)
    tms.clock.sleep(1.9 * HOURS)
    chat.say("tomorrow")
    tms.clock.sleep(0.5 * HOURS)
    worker.remind_and_hand_over(tms.clock)
    assert not any("reminder" in text.lower() for text in agent_messages(chat))


def test_late_answer_after_no_reply_is_still_rescued(tms):
    chat = Chat(tms)
    run_for(tms, 6)
    assert chat.state == "handed_to_ops"
    chat.say("tomorrow evening", "yes")
    assert chat.state == "resolved" and len(chat.writes) == 1


def test_poll_stores_all_pages_once_and_limits_contact(tms):
    for number in range(70):
        tms.add_ndr(attempted_at=f"2026-12-29T03:{number % 60:02d}:00.000Z")
    newest = tms.add_ndr(attempted_at="2026-12-29T09:00:00.000Z")
    assert worker.poll(tms.client(), "key-a") == 71
    assert worker.poll(tms.client(), "key-a") == 0
    assert worker.start_new_conversations(tms.clock, 5, "key-a") == 5
    with Session() as session:
        contacted = session.scalars(select(models.Ndr.awb).join(Conversation, Conversation.ndr_pk == models.Ndr.id)).all()
    assert len(contacted) == 5 and newest["awb"] in contacted


def test_a_failing_job_never_stops_the_worker():
    def broken():
        raise RuntimeError("boom")
    assert worker.safely(broken) is None


def test_startup_catches_up_on_reminders(tms):
    chat = Chat(tms)
    tms.clock.sleep(50 * HOURS)  # the free service was asleep
    worker.catch_up(tms.clock)
    assert len(agent_messages(chat)) == 2


@pytest.fixture
def hook(monkeypatch, tms):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "hook-secret")
    monkeypatch.setattr(config, "TMS_API_KEY", "key-a")
    monkeypatch.setattr(webhook, "tms_client", lambda: tms.client())
    return TestClient(app)


@pytest.mark.parametrize("wrap", [lambda n: n, lambda n: {"event": "ndr.created", "data": n}, lambda n: {"event": "ndr.created", "awb": n["awb"]}])
def test_webhook_twice_makes_one_conversation(hook, tms, wrap):
    body = wrap(tms.add_ndr())
    for _ in range(2):
        assert hook.post("/webhooks/tms/hook-secret", json=body).json() == {"ok": True, "stored": True}
    with Session() as session:
        assert len(session.scalars(select(Conversation)).all()) == 1
        assert len(session.scalars(select(Event).where(Event.kind == "webhook_received")).all()) == 2


def test_webhook_rejects_a_wrong_secret_and_survives_nonsense(hook, monkeypatch):
    assert hook.post("/webhooks/tms/wrong", json={}).status_code == 404
    assert hook.post("/webhooks/tms/hook-secret", content="{").status_code == 400
    assert hook.post("/webhooks/tms/hook-secret", json=[1]).json()["stored"] is False
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "")
    assert hook.post("/webhooks/tms/", json={}).status_code in (404, 405)


def test_worker_rests_when_nobody_uses_the_site(monkeypatch):
    monkeypatch.setattr(worker, "last_used", 1000)
    assert worker.should_run(now=1200, last_run=1190)      # in use: every tick
    assert not worker.should_run(now=1400, last_run=1290)  # quiet: rest
    assert worker.should_run(now=3100, last_run=1290)      # quiet for 30 minutes: look once


def test_pings_do_not_count_as_use_but_customers_do(monkeypatch):
    web = TestClient(app)
    monkeypatch.setattr(worker, "last_used", -1)
    for path in ("/ping", "/healthz", "/login"):
        web.get(path)
    assert worker.last_used == -1
    web.get("/chat/unknown")
    assert worker.last_used > 0
