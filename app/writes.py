"""The only code that writes to the TMS. Save first, then send, always with the same key."""
import hashlib
import json
import logging
import threading
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Event, Session, Tenant, TmsWrite, add_event, decrypt
from app.demo_tms import client_for
from app.tms_client import Clock, TmsError, backoff_seconds, find_field

log = logging.getLogger(__name__)

PATHS = {
    "reattempt": "reattempt",
    "address": "address",
    "prepaid": "payment-mode",
    "rto": "rto",
    "opt_out": "opt-out",
}
MAX_TRIES = 4
BUDGET_SECONDS = 20     # how long a customer may wait for one write
LONGEST_PAUSE = 1800    # an uncertain write is retried at least every 30 minutes

_locks = defaultdict(threading.Lock)  # write id -> lock, so two threads never send one write together


class AlreadyBooked(Exception):
    """This NDR already has a re-attempt. A different one must go to ops."""

    def __init__(self, write):
        super().__init__("this NDR already has a re-attempt")
        self.write = write


def make_key(tenant_id, ndr_id, action, payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(f"{tenant_id}|{ndr_id}|{action}|{canonical}".encode()).hexdigest()


def queue_write(ndr, action, payload, conversation_id=None, clock=None):
    """Save the intended write. No HTTP here. The same write twice returns the same row."""
    clock = clock or Clock()
    key = make_key(ndr.tenant_id, ndr.ndr_id, action, payload)
    write = TmsWrite(
        tenant_id=ndr.tenant_id, ndr_pk=ndr.id, conversation_id=conversation_id, awb=ndr.awb,
        action=action, payload=payload, idempotency_key=key, status="pending", attempts=0,
        # The caller sends it now. The worker only steps in if that did not happen.
        next_attempt_at=clock.now() + timedelta(seconds=60),
    )
    with Session() as session:
        existing = find_existing(session, ndr, action, key)
        if existing:
            return existing
        session.add(write)
        try:
            session.commit()
            return write
        except IntegrityError:  # another thread saved one a moment ago
            session.rollback()
            existing = find_existing(session, ndr, action, key)
            if existing is None:
                raise
            return existing


def find_existing(session, ndr, action, key):
    same = session.scalar(select(TmsWrite).where(TmsWrite.idempotency_key == key))
    if same:
        return same
    if action == "reattempt":
        booked = session.scalar(select(TmsWrite).where(
            TmsWrite.ndr_pk == ndr.id, TmsWrite.action == "reattempt", TmsWrite.status != "rejected"))
        if booked:
            raise AlreadyBooked(booked)
    return None


def deliver(write_id, client):
    """Send a saved write until it is confirmed, rejected or uncertain. Returns the row."""
    with _locks[write_id]:
        write = load(write_id)
        if write.status in ("confirmed", "rejected"):
            return write
        clock = client.clock
        deadline = clock.now().timestamp() + BUDGET_SECONDS
        # True once an earlier try may have reached the TMS without us seeing the answer.
        maybe_done = write.attempts > 0

        for attempt in range(MAX_TRIES):
            record_try(write)  # saved before sending, so a crash cannot hide it
            reply = client.send_once("POST", f"/v1/shipments/{write.awb}/{PATHS[write.action]}",
                                     deadline, body=write.payload, idempotency_key=write.idempotency_key)
            add_event("tms_attempt", {"action": write.action, "try": write.attempts, "http_status": reply.status,
                                      "error": reply.error}, write.ndr_pk, write.conversation_id)
            if reply.status and 200 <= reply.status < 300:
                return finish(write, "confirmed", reply, clock)
            if reply.status and 400 <= reply.status < 500 and reply.status != 429:
                # A refusal after a lost answer can mean "you already did this". Look first.
                seen = seen_in_timeline(write, client) if maybe_done else False
                status = {True: "confirmed", False: "rejected", None: "uncertain"}[seen]
                return finish(write, status, reply, clock)
            if reply.status != 429:
                maybe_done = True
            if clock.now().timestamp() >= deadline:
                break
            if attempt < MAX_TRIES - 1 and reply.status != 429:  # after a 429 the rate limiter waits
                clock.sleep(backoff_seconds(attempt))

        found = seen_in_timeline(write, client)
        return finish(write, "confirmed" if found else "uncertain", reply, clock)


def seen_in_timeline(write, client):
    """True: the TMS shows our write. False: it does not. None: we could not find out."""
    # Checked on the real sandbox, see docs/tms_findings.md. Example entry:
    # {"event": "REATTEMPT_SCHEDULED", "detail": "2026-12-28 evening: note"}
    event, fields = {
        "reattempt": ("REATTEMPT_SCHEDULED", ("date", "slot")), "address": ("ADDRESS_UPDATED", ("line1", "pincode")),
        "prepaid": ("PAYMENT_LINK_SENT", ()), "rto": ("RTO_CONFIRMED", ()), "opt_out": ("CUSTOMER_OPTED_OUT", ()),
    }[write.action]
    try:
        shipment = client.get_shipment(write.awb, tries=3, budget=8)
    except TmsError:
        return None
    timeline = find_field(shipment, "timeline")
    if not isinstance(timeline, list):
        return None
    for entry in timeline:
        if entry.get("event") == event and all(write.payload[field] in str(entry.get("detail")) for field in fields):
            return True
    return False


def load(write_id):
    with Session() as session:
        return session.get_one(TmsWrite, write_id)


def record_try(write):
    with Session() as session:
        row = session.get_one(TmsWrite, write.id)
        row.attempts += 1
        write.attempts = row.attempts
        session.commit()


def finish(write, status, reply, clock):
    with Session() as session:
        row = session.get_one(TmsWrite, write.id)
        row.status = status
        row.last_error = None if status == "confirmed" else f"{reply.status} {reply.error}"[:300]
        if status == "confirmed":
            row.confirmed_at = clock.now()
        if status == "uncertain":
            pause = min(30 * 2 ** (row.attempts // MAX_TRIES), LONGEST_PAUSE)
            row.next_attempt_at = clock.now() + timedelta(seconds=pause)
        session.add(Event(
            ndr_pk=row.ndr_pk, conversation_id=row.conversation_id, kind=f"tms_{status}",
            detail={"action": row.action, "http_status": reply.status, "error": reply.error, "tries": row.attempts},
        ))
        session.commit()
        return row


def newer_write_exists(write):
    """True when the same kind of write was made for this NDR after this one."""
    with Session() as session:
        return session.scalar(select(TmsWrite.id).where(
            TmsWrite.ndr_pk == write.ndr_pk, TmsWrite.action == write.action, TmsWrite.id > write.id,
            TmsWrite.status != "rejected").limit(1)) is not None


def tenant_key(tenant_id):
    with Session() as session:
        return decrypt(session.get_one(Tenant, tenant_id).key_encrypted)


def client_for_tenant(tenant_id):
    return client_for(tenant_key(tenant_id))


def resume_writes(make_client=client_for_tenant, clock=None, only_due=True, on_done=None):
    """Send every unfinished write again, with its original key. On startup, only_due=False.
    on_done(write_id) lets the agent update the conversation."""
    query = select(TmsWrite.id, TmsWrite.tenant_id).where(TmsWrite.status.in_(["pending", "uncertain"]))
    if only_due:
        query = query.where(TmsWrite.next_attempt_at <= (clock or Clock()).now())
    with Session() as session:
        waiting = session.execute(query.order_by(TmsWrite.id)).all()
    for write_id, tenant_id in waiting:
        try:
            deliver(write_id, make_client(tenant_id))
            if on_done:
                on_done(write_id)
        except Exception as error:  # one broken write must not block the others
            log.error("Could not resume write %s: %s", write_id, type(error).__name__)
    return len(waiting)
