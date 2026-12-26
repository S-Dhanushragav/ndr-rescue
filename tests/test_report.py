import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import agent, config, report
from app.main import app
from tests.helpers import Chat

DAY = date(2026, 12, 29)
OURS = ["console", "poller"]


@pytest.fixture
def busy_day(tms):
    Chat(tms, brand="Plum").say("tomorrow evening", "yes")
    Chat(tms, brand="Plum", reason_code="CUSTOMER_REFUSED").say("cancel it", "yes")
    Chat(tms, brand="boAt").say("call me")
    Chat(tms, brand="boAt", source="eval").say("tomorrow evening", "yes")
    Chat(tms, brand="boAt", source="demo").say("tomorrow evening", "yes")


def test_totals_brands_and_reasons(busy_day):
    r = report.daily_report(DAY, OURS)
    total = r["total"]
    assert (total["contacted"], total["resolved"], total["rescued"], total["returned"], total["waiting"]) == (3, 2, 1, 1, 1)
    assert [(name, s["contacted"], s["rescued"]) for name, s in r["brands"]] == [("Plum", 2, 1), ("boAt", 1, 0)]
    assert dict(r["handovers"]) == {"customer asked for a person": 1}
    assert r["saving"] == [150, 200]


def test_cost_counts_every_message_we_sent(busy_day):
    total = report.daily_report(DAY, OURS)["total"]
    # Plum rescue 3 messages, Plum return 3, boAt 2. One rescue carries the cost of all of them.
    assert total["cost_per_rescue"] == pytest.approx(8 * 0.115)


def test_above_the_limit(tms):
    chat = Chat(tms)
    chat.say("tomorrow evening", "yes")
    assert not report.daily_report(DAY, OURS)["over_limit"]
    agent.set_takeover(chat.id, True, tms.clock)
    for _ in range(100):
        agent.send_as_ops(chat.id, "hello", tms.clock)
    assert report.daily_report(DAY, OURS)["over_limit"]


def test_a_day_starts_at_midnight_in_india(tms):
    tms.clock.time = datetime(2026, 12, 29, 18, 29, tzinfo=timezone.utc)  # 23:59 IST
    Chat(tms)
    tms.clock.time = datetime(2026, 12, 29, 18, 31, tzinfo=timezone.utc)  # 00:01 IST the next day
    Chat(tms)
    assert report.daily_report(DAY, OURS)["total"]["contacted"] == 1
    week = report.daily_report(DAY + timedelta(days=1), OURS)["week"]
    assert [s["contacted"] for _, s in week] == [1, 1, 0, 0, 0, 0, 0]  # newest day first


def test_empty_day():
    r = report.daily_report(DAY, OURS)
    assert r["total"]["cost_per_rescue"] is None and r["brands"] == [] and not r["over_limit"]


def test_same_numbers_as_the_console_cards(busy_day):
    from app.console import metrics
    total, cards = report.daily_report(DAY, OURS)["total"], metrics()
    assert (cards["Contacted"], cards["Rescued"], cards["Cost per rescue (estimate)"]) == (3, 1, f"₹{total['cost_per_rescue']:.2f}")


def test_csv(busy_day):
    rows = list(csv.reader(io.StringIO(report.as_csv(report.daily_report(DAY, OURS), str).lstrip("\ufeff"))))
    assert rows[1][:6] == ["2026-12-29", "All", "All", "3", "2", "1"]
    assert report.plain_cell("=1+1") == "'=1+1" and report.plain_cell("Plum") == "Plum" and report.plain_cell("") == ""


def test_pages_need_login_and_open(monkeypatch, tms):
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "pw")
    web = TestClient(app, follow_redirects=False)
    for path in ("/console/report", "/console/report.csv"):
        assert web.get(path).headers["location"] == "/login"
    web.post("/login", data={"username": "ops", "password": "pw"})
    assert web.get("/console/report?day=nonsense").status_code == 200
    assert web.get("/console/report?day=2020-01-01").status_code == 200
    answer = web.get("/console/report.csv?day=2026-12-01")
    assert answer.headers["content-type"].startswith("text/csv") and "ndr-report-2026-12-01.csv" in answer.headers["content-disposition"]


def test_names_are_readable():
    from app.console import nice
    assert [nice(x) for x in ("boAt", "CUSTOMER_REFUSED", "COD_NOT_READY", "no reply", None)] == \
        ["boAt", "Customer refused", "COD not ready", "No reply", ""]
