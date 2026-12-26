import threading
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import models, writes
from app.models import Event, Session, TmsWrite

EVENING = {"date": "2026-12-30", "slot": "evening", "note": ""}
MORNING = {"date": "2026-12-30", "slot": "morning", "note": ""}


@pytest.fixture
def ndr(tms):
    return models.save_ndr(models.save_tenant("key-a").id, tms.add_ndr())


def book(ndr, tms, payload=EVENING, action="reattempt"):
    write = writes.queue_write(ndr, action, payload, clock=tms.clock)
    return writes.deliver(write.id, tms.client())


@pytest.mark.parametrize("fault", ["500_before", "500_after", "timeout_after"])
def test_lost_response_books_once_with_the_same_key(ndr, tms, fault):
    tms.fail("/reattempt", fault, times=2)
    write = book(ndr, tms)
    assert write.status == "confirmed"
    assert write.attempts == 3
    assert len(tms.done_actions("reattempt")) == 1
    assert tms.keys_sent() == [write.idempotency_key] * 3


def test_row_is_saved_before_any_http_call(ndr, tms):
    write = writes.queue_write(ndr, "reattempt", EVENING, clock=tms.clock)
    assert tms.requests == []
    assert writes.load(write.id).status == "pending"


def test_restart_between_saving_and_sending_finishes_once(ndr, tms):
    writes.queue_write(ndr, "reattempt", EVENING, clock=tms.clock)
    # The process dies here. On startup we resume everything that is unfinished.
    assert writes.resume_writes(lambda tenant: tms.client(), tms.clock, only_due=False) == 1
    assert writes.resume_writes(lambda tenant: tms.client(), tms.clock, only_due=False) == 0
    assert len(tms.done_actions("reattempt")) == 1


def test_restart_after_the_tms_did_it_but_before_we_knew(ndr, tms):
    write = writes.queue_write(ndr, "reattempt", EVENING, clock=tms.clock)
    writes.record_try(write)
    tms.client().send_once("POST", f"/v1/shipments/{ndr.awb}/reattempt", 10**12,
                           body=EVENING, idempotency_key=write.idempotency_key)
    writes.resume_writes(lambda tenant: tms.client(), tms.clock, only_due=False)
    assert writes.load(write.id).status == "confirmed"
    assert len(tms.done_actions("reattempt")) == 1


@pytest.mark.parametrize("second", [EVENING, MORNING])
def test_two_simultaneous_confirms_book_once(ndr, tms, second):
    start, results = threading.Barrier(2), []

    def confirm(payload):
        start.wait()
        try:
            results.append(book(ndr, tms, payload).status)
        except writes.AlreadyBooked:
            results.append("already booked")

    threads = [threading.Thread(target=confirm, args=(p,)) for p in (EVENING, second)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(results) == 2 and "confirmed" in results
    assert len(tms.done_actions("reattempt")) == 1


def test_different_slot_after_booking_makes_no_call(ndr, tms):
    book(ndr, tms)
    calls = len(tms.requests)
    with pytest.raises(writes.AlreadyBooked):
        writes.queue_write(ndr, "reattempt", MORNING, clock=tms.clock)
    assert len(tms.requests) == calls


def test_database_itself_refuses_a_second_reattempt(ndr, tms):
    book(ndr, tms)
    with Session() as session, pytest.raises(IntegrityError):
        session.add(TmsWrite(tenant_id=ndr.tenant_id, ndr_pk=ndr.id, awb=ndr.awb, action="reattempt",
                             payload=MORNING, idempotency_key="other", next_attempt_at=tms.clock.now()))
        session.commit()


def test_rejected_date_is_not_retried_and_allows_a_new_date(ndr, tms):
    rejected = book(ndr, tms, {**EVENING, "date": "2027-01-03"})  # a Sunday
    assert (rejected.status, rejected.attempts) == ("rejected", 1)
    assert "BAD_DATE" in rejected.last_error
    assert book(ndr, tms).status == "confirmed"


def test_retries_run_out_but_timeline_shows_the_write(ndr, tms):
    tms.fail("/reattempt", "timeout_after", times=4)
    write = book(ndr, tms)
    assert write.status == "confirmed"
    assert len(tms.done_actions("reattempt")) == 1


def test_uncertain_write_keeps_its_key_and_blocks_a_new_slot(ndr, tms):
    tms.fail("/reattempt", "500_before", times=4)
    write = book(ndr, tms)
    assert write.status == "uncertain"
    with pytest.raises(writes.AlreadyBooked):
        writes.queue_write(ndr, "reattempt", MORNING, clock=tms.clock)

    assert writes.resume_writes(lambda tenant: tms.client(), tms.clock) == 0  # not due yet
    tms.clock.sleep(3600)
    assert writes.resume_writes(lambda tenant: tms.client(), tms.clock) == 1
    assert writes.load(write.id).status == "confirmed"
    assert set(tms.keys_sent()) == {write.idempotency_key}
    assert len(tms.done_actions("reattempt")) == 1


def test_refusal_after_a_lost_answer_checks_the_timeline(ndr, tms, monkeypatch):
    # The TMS did it, the answer was lost, and the retry is refused as a duplicate.
    tms.fail("/reattempt", "500_after")
    normal_write = tms.write
    monkeypatch.setattr(tms, "write", lambda *args: (409, {"error": {"code": "DUPLICATE"}})
                        if tms.done else normal_write(*args))
    assert book(ndr, tms).status == "confirmed"


@pytest.mark.parametrize("fault,status", [("timeout_after", "confirmed"), ("500_before", "uncertain")])
def test_prepaid_is_claimed_only_when_the_timeline_shows_it(ndr, tms, fault, status):
    tms.fail("/payment-mode", fault, times=4)
    assert book(ndr, tms, {"mode": "prepaid"}, "prepaid").status == status


def test_one_broken_write_does_not_stop_the_others(ndr, tms):
    other = models.save_ndr(ndr.tenant_id, tms.add_ndr())
    first = writes.queue_write(ndr, "reattempt", EVENING, clock=tms.clock)
    second = writes.queue_write(other, "reattempt", EVENING, clock=tms.clock)
    clients = iter([None, tms.client()])  # the first client is broken
    writes.resume_writes(lambda tenant: next(clients), tms.clock, only_due=False)
    assert writes.load(first.id).status == "pending"
    assert writes.load(second.id).status == "confirmed"


def test_same_write_for_two_tenants_gets_two_keys():
    assert writes.make_key(1, "N1", "rto", {"a": 1}) != writes.make_key(2, "N1", "rto", {"a": 1})
    assert writes.make_key(1, "N1", "rto", {"a": 1, "b": 2}) == writes.make_key(1, "N1", "rto", {"b": 2, "a": 1})


def test_tms_result_is_on_the_timeline(ndr, tms):
    tms.fail("/reattempt", "500_before")
    book(ndr, tms)
    with Session() as session:
        event = session.scalar(select(Event).where(Event.kind == "tms_confirmed"))
        tries = session.scalars(select(Event).where(Event.kind == "tms_attempt").order_by(Event.id)).all()
    assert [t.detail["http_status"] for t in tries] == [500, 200]
    assert event.detail["action"] == "reattempt" and event.ndr_pk == ndr.id


def test_times_come_back_with_a_timezone(ndr, tms):
    write = book(ndr, tms)
    assert abs(writes.load(write.id).confirmed_at - tms.clock.now()) < timedelta(seconds=1)
