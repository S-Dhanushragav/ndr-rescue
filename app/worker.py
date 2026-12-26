"""Background work: read NDRs, start conversations, remind once, hand over, retry writes."""
import logging
import threading
import time
from datetime import timedelta

from sqlalchemy import func, select, update

from app import agent, config, replies, writes
from app.demo_tms import DEMO_KEY, client_for
from app.models import Conversation, Event, Message, Ndr, Session, save_ndr, save_tenant
from app.tms_client import Clock

log = logging.getLogger(__name__)
TICK_SECONDS = 15
# Free Neon sleeps after 5 quiet minutes and has a monthly limit. A pinger keeps this app awake,
# so when nobody uses the site we look at the database only every 30 minutes.
BUSY_SECONDS = 300
IDLE_GAP_SECONDS = 1800
USED_BY_PEOPLE = ("/console", "/chat/", "/api/eval/", "/webhooks/")
last_used = time.monotonic()  # only a hint: losing it at a restart is harmless


def note_use(path):
    """Called for every request. Pings and the login page do not count."""
    global last_used
    if path.startswith(USED_BY_PEOPLE):
        last_used = time.monotonic()


def should_run(now, last_run):
    """Every tick while the site is in use, otherwise every 30 minutes."""
    return now - last_used < BUSY_SECONDS or now - last_run >= IDLE_GAP_SECONDS


def poll(client, api_key):
    """Read every page of open NDRs and store the new ones. Returns how many were new."""
    tenant = save_tenant(api_key)
    with Session() as session:
        known = set(session.scalars(select(Ndr.ndr_id).where(Ndr.tenant_id == tenant.id)))
    new = 0
    for raw in client.all_ndrs("open"):
        if raw["ndr_id"] not in known:
            save_ndr(tenant.id, raw)
            known.add(raw["ndr_id"])
            new += 1
    return new


def start_new_conversations(clock, limit, api_key, source="poller"):
    """Contact the most recent failed deliveries first, at most `limit` in one round."""
    tenant = save_tenant(api_key)
    has_one = select(Conversation.id).where(Conversation.ndr_pk == Ndr.id).exists()
    with Session() as session:
        waiting = session.scalars(select(Ndr).where(Ndr.tenant_id == tenant.id, ~has_one)).all()
    waiting.sort(key=lambda ndr: str(ndr.raw.get("attempted_at", "")), reverse=True)
    for ndr in waiting[:limit]:
        agent.start_conversation(ndr, source, clock)
    return len(waiting[:limit])


def remind_and_hand_over(clock):
    """One reminder when the customer is silent. Still silent later: hand over to ops."""
    last_message = select(func.max(Message.created_at)).where(Message.conversation_id == Conversation.id).scalar_subquery()
    oldest = clock.now() - timedelta(seconds=min(config.REMINDER_AFTER_SECONDS, config.HANDOFF_AFTER_SECONDS))
    with Session() as session:
        silent = session.scalars(select(Conversation.id).where(
            Conversation.state.in_(["collecting", "awaiting_confirm"]), Conversation.human_takeover.is_(False),
            last_message <= oldest)).all()
    for conversation_id in silent:
        try:
            remind_or_hand_over(conversation_id, clock)
        except Exception as error:  # one broken conversation must not block the others
            log.error("Reminder failed: %s", type(error).__name__)


def remind_or_hand_over(conversation_id, clock):
    with agent.lock_for(conversation_id), Session() as session:
        conversation = session.get_one(Conversation, conversation_id)
        ndr = session.get_one(Ndr, conversation.ndr_pk)
        last = session.scalar(select(func.max(Message.created_at)).where(Message.conversation_id == conversation_id))
        silent_for = (clock.now() - last).total_seconds()
        # Look again: the customer or ops may have acted since the list was made.
        if conversation.state not in ("collecting", "awaiting_confirm") or conversation.human_takeover or agent.is_opted_out(session, ndr):
            return
        if conversation.reminder_sent_at is None:
            if silent_for < config.REMINDER_AFTER_SECONDS:
                return
            # Only the first UPDATE changes a row, so two processes can never both remind.
            first = session.execute(update(Conversation).where(
                Conversation.id == conversation_id, Conversation.reminder_sent_at.is_(None)
            ).values(reminder_sent_at=clock.now())).rowcount
            if first:
                text = replies.say("reminder", conversation.language, brand=ndr.brand, item=replies.item_text(ndr))
                agent.add_messages(session, conversation_id, "agent", [text], clock)
                session.add(Event(ndr_pk=ndr.id, conversation_id=conversation_id, kind="reminder_sent", detail={}, created_at=clock.now()))
        elif silent_for >= config.HANDOFF_AFTER_SECONDS:
            conversation.state = "handed_to_ops"
            conversation.data = {**conversation.data, "ops_reason": "no reply"}
            session.add(Event(ndr_pk=ndr.id, conversation_id=conversation_id, kind="handed_to_ops",
                              detail={"reason": "no reply"}, created_at=clock.now()))
        session.commit()


def catch_up(clock=None):
    """Runs once at every startup, because the free service sleeps and may miss due work."""
    clock = clock or Clock()
    for job in (lambda: writes.resume_writes(only_due=False, on_done=agent.after_late_write), lambda: remind_and_hand_over(clock)):
        safely(job)


def safely(job):
    """One failure must never stop the thread."""
    try:
        return job()
    except Exception as error:
        log.error("Background job failed: %s", type(error).__name__)


def poll_and_contact(clock):
    key, source = (DEMO_KEY, "demo") if config.demo_on() else (config.TMS_API_KEY, "poller")
    safely(lambda: poll(client_for(key), key))
    # Runs even if a page failed: the NDRs we did read should not wait.
    safely(lambda: start_new_conversations(clock, config.AUTO_CONTACT_LIMIT, key, source))


def loop(stop, clock=None):
    clock = clock or Clock()
    next_poll = clock.now()
    last_run = time.monotonic()
    while not stop.is_set():
        if not should_run(time.monotonic(), last_run):
            stop.wait(TICK_SECONDS)
            continue
        last_run = time.monotonic()
        safely(lambda: writes.resume_writes(on_done=agent.after_late_write))
        safely(lambda: remind_and_hand_over(clock))
        if (config.TMS_API_KEY or config.demo_on()) and clock.now() >= next_poll:
            poll_and_contact(clock)
            next_poll = clock.now() + timedelta(seconds=config.POLL_INTERVAL_SECONDS)
        stop.wait(TICK_SECONDS)


def start(stop):
    """One thread: catch up first, then keep going only if the poller is enabled."""
    def run():
        catch_up()
        if config.POLLER_ENABLED or config.demo_on():
            loop(stop)
    threading.Thread(target=run, daemon=True).start()
