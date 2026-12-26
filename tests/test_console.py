import pytest
from fastapi.testclient import TestClient

from app import config, console, models, writes
from app.main import app
from tests.helpers import Chat


@pytest.fixture
def web(monkeypatch, tms):
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "right-password")
    monkeypatch.setattr(config, "TMS_API_KEY", "key-a")
    monkeypatch.setattr(console, "tms_client", lambda: tms.client())
    monkeypatch.setattr(writes, "client_for_tenant", lambda tenant: tms.client())
    return TestClient(app, follow_redirects=False)


@pytest.fixture
def ops(web):
    response = web.post("/login", data={"username": "ops", "password": "right-password"})
    assert response.status_code == 303 and "httponly" in response.headers["set-cookie"].lower()
    return web


def test_wrong_password_fails(web, monkeypatch):
    assert web.post("/login", data={"username": "ops", "password": "wrong"}).status_code == 401
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "")
    assert web.post("/login", data={"username": "ops", "password": ""}).status_code == 401


def test_pages_need_login(web, tms):
    chat = Chat(tms)
    for method, path in [("GET", "/console"), ("GET", f"/console/c/{chat.id}"), ("POST", f"/console/c/{chat.id}/takeover"),
                         ("POST", f"/console/c/{chat.id}/send"), ("POST", f"/console/c/{chat.id}/release")]:
        response = web.request(method, path)
        assert response.status_code == 303 and response.headers["location"] == "/login", path
    web.cookies.set("ops_login", "forged.cookie")
    assert web.get("/console").status_code == 303
    assert web.post("/console/test-ndr", data={"reason": "COD_NOT_READY"}).headers["location"] == "/login"


def test_takeover_send_release(ops, tms):
    chat = Chat(tms)
    ops.post(f"/console/c/{chat.id}/send", data={"text": "too early"})
    ops.post(f"/console/c/{chat.id}/takeover")
    assert chat.say("tomorrow evening") == ""
    ops.post(f"/console/c/{chat.id}/send", data={"text": "Hello from the team"})
    page = ops.get(f"/chat/{chat.row.chat_token}").text
    assert "Hello from the team" in page and "too early" not in page
    ops.post(f"/console/c/{chat.id}/release")
    assert "YES" in chat.say("tomorrow evening")


def test_stop_blocks_ops_messages_too(ops, tms):
    chat = Chat(tms)
    ops.post(f"/console/c/{chat.id}/takeover")
    chat.say("STOP")
    ops.post(f"/console/c/{chat.id}/send", data={"text": "please come back"})
    assert "please come back" not in ops.get(f"/chat/{chat.row.chat_token}").text


def test_customer_text_is_escaped_and_phone_is_masked(ops, tms):
    chat = Chat(tms)
    chat.say("<script>alert(1)</script>")
    for page in (ops.get(f"/console/c/{chat.id}").text, ops.get(f"/chat/{chat.row.chat_token}").text):
        assert "<script>alert(1)" not in page and "&lt;script&gt;alert(1)" in page
        assert chat.ndr.raw["customer"]["phone"] not in page


def test_chat_needs_no_login_but_needs_the_token(web, tms):
    chat = Chat(tms)
    assert web.get(f"/chat/{chat.row.chat_token}").status_code == 200
    assert web.get("/chat/guess").status_code == 404 and web.get(f"/chat/{chat.id}").status_code == 404
    web.post(f"/chat/{chat.row.chat_token}", data={"text": "tomorrow evening"})
    assert chat.state == "awaiting_confirm"


def test_ops_finish_uses_the_safety_rules(ops, tms):
    chat = Chat(tms)
    url, form = f"/console/c/{chat.id}/finish", {"action": "reattempt", "slot": "evening"}
    days = console.agent.allowed_days(tms.clock.now().astimezone(console.IST))
    assert "Saved" in ops.post(url, data={**form, "day": days[1].isoformat()}).headers["location"]
    assert "Not+sent" in ops.post(url, data={**form, "day": days[2].isoformat()}).headers["location"]
    assert "already" in ops.post(url, data={"action": "rto"}).headers["location"]
    assert len(chat.writes) == 1 and chat.state == "resolved"


def test_filters_and_metrics(ops, tms):
    booked, waiting, hook = Chat(tms, brand="Plum"), Chat(tms, brand="Snitch"), Chat(tms, source="eval", brand="Wakefit")
    booked.say("tomorrow evening", "yes")
    returned = Chat(tms, brand="boAt")
    returned.say("cancel it", "yes")
    numbers = console.metrics()
    assert (numbers["Contacted"], numbers["Resolved"], numbers["Rescued"], numbers["Rescued %"]) == (3, 2, 1, "33%")
    assert console.metrics(include_eval=True)["Contacted"] == 4
    page = ops.get("/console?brand=Snitch&part=true").text
    assert waiting.ndr.awb + "<" in page and booked.ndr.awb + "<" not in page
    assert hook.ndr.awb + "<" not in ops.get("/console").text
    assert ops.get("/console", params={"q": "%"}).text.count("/console/c/") == 0


def test_needs_a_human_comes_first(ops, tms):
    first = Chat(tms)
    first.say("call me")
    tms.clock.sleep(60)
    second = Chat(tms)
    page = ops.get("/console?part=true").text
    assert page.index(first.id) < page.index(second.id)


def test_create_test_ndr(ops, tms, monkeypatch):
    made = tms.add_ndr()
    normal = tms.handle

    def handle(request):
        if request.url.path == "/v1/sandbox/ndr":
            return console_reply(made)
        return normal(request)

    import httpx
    console_reply = lambda body: httpx.Response(201, json=body)
    monkeypatch.setattr(tms, "handle", handle)
    location = ops.post("/console/test-ndr", data={"reason": "COD_NOT_READY", "language": "ta"}).headers["location"]
    assert location.startswith("/console/c/") and ops.get(location).status_code == 200
    with models.Session() as session:
        assert session.scalar(models.select(models.Ndr)).awb == made["awb"]
