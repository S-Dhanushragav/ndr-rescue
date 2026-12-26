"""The conversation. Rules or the LLM give facts; this file decides the next step."""
import logging
import re
import threading
from collections import defaultdict
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import llm, replies, writes
from app.masking import known_details
from app.models import Conversation, Event, Message, Ndr, OptOut, Session, TmsWrite
from app.tms_client import Clock, TmsError
from app.understand import understand

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}  # hour in IST after which a slot is over
ADDRESS_FIELDS = ("line1", "landmark", "pincode")
MAX_MISUNDERSTOOD = 3
FIRST_QUESTION = {"ADDRESS_ISSUE": "address", "CUSTOMER_REFUSED": "retry", "COD_NOT_READY": "pay"}

_locks = defaultdict(threading.RLock)  # one per conversation, so two messages at once cannot both write


def lock_for(conversation_id):
    return _locks[conversation_id]


class Turn:
    """Everything needed while answering one message."""

    def __init__(self, conversation, ndr, client, clock):
        self.conversation = conversation
        self.ndr = ndr
        self.client = client
        self.clock = clock
        self.data = dict(conversation.data)
        self.texts = []

    @property
    def now(self):
        return self.clock.now().astimezone(IST)

    def say(self, key, **values):
        self.texts.append(replies.say(key, self.conversation.language, **values))

    def day(self, day):
        return replies.day_text(date.fromisoformat(day) if isinstance(day, str) else day, self.conversation.language)

    def slot(self, slot):
        return replies.slot_text(slot, self.conversation.language)


# ---------- start ----------

def start_conversation(ndr, source, clock=None):
    """Returns (conversation, texts sent now). An open conversation is reused, never duplicated."""
    clock = clock or Clock()
    with lock_for(f"ndr-{ndr.id}"):
        with Session() as session:
            latest = latest_conversation(session, ndr.id)
            if latest and latest.state != "closed":
                return latest, []
            blocked = is_opted_out(session, ndr)
            conversation = Conversation(
                tenant_id=ndr.tenant_id, ndr_pk=ndr.id, source=source,
                state="opted_out" if blocked else "collecting",
                language=ndr.raw["customer"].get("preferred_language") or "en",
                data={"asking": FIRST_QUESTION.get(ndr.reason_code, "when")}, created_at=clock.now(),
            )
            session.add(conversation)
            try:
                session.flush()
            except IntegrityError:  # another process started it a moment ago
                session.rollback()
                return latest_conversation(session, ndr.id), []
            texts = [] if blocked else [replies.opening(ndr)]
            add_messages(session, conversation.id, "agent", texts, clock)
            session.add(Event(ndr_pk=ndr.id, conversation_id=conversation.id, created_at=clock.now(),
                              kind="blocked_by_opt_out" if blocked else "conversation_started", detail={"source": source}))
            session.commit()
            return conversation, texts


def latest_conversation(session, ndr_pk):
    return session.scalar(select(Conversation).where(Conversation.ndr_pk == ndr_pk)
                          .order_by(Conversation.created_at.desc()).limit(1))


def is_opted_out(session, ndr):
    return session.scalar(select(OptOut.id).where(
        OptOut.tenant_id == ndr.tenant_id, OptOut.phone_hash == ndr.phone_hash)) is not None


def add_messages(session, conversation_id, sender, texts, clock):
    for text in texts:
        session.add(Message(conversation_id=conversation_id, sender=sender, text=text, created_at=clock.now()))


# ---------- one customer message ----------

def handle_message(conversation_id, text, client, clock=None):
    """Save the message, decide, write to the TMS if confirmed, and return the replies."""
    clock = clock or client.clock
    text = text.replace("\x00", "").strip()[:2000]
    with lock_for(conversation_id):
        with Session() as session:
            conversation = session.get_one(Conversation, conversation_id)
            ndr = session.get_one(Ndr, conversation.ndr_pk)
            blocked = is_opted_out(session, ndr)
            replaced = latest_conversation(session, ndr.id).id != conversation.id
            add_messages(session, conversation_id, "customer", [text], clock)
            conversation.last_customer_at = clock.now()
            session.commit()
        if blocked or replaced or conversation.state == "opted_out":
            return []  # after STOP we never send anything again

        turn = Turn(conversation, ndr, client, clock)
        facts = understand(text, turn.now.date(), asking=turn.data.get("asking", ""),
                           missing=turn.data.get("missing", ()), city=ndr.raw["address"].get("city", ""))
        if conversation.human_takeover and facts.intent != "opt_out":
            return []  # a person is handling this; only STOP still works
        if facts.language:
            conversation.language = facts.language
        if may_use_llm(turn, facts):
            ask_llm(turn, facts, text)
        decide(turn, facts)
        save_turn(turn)
        return turn.texts


def may_use_llm(turn, facts):
    """Only for messages the rules could not read, and never while an address may be in them."""
    data = turn.data
    about_address = facts.address_like or data.get("asking") == "address" or data.get("want") == "address" \
        or data.get("confirm", {}).get("action") == "address"
    return facts.intent == "unknown" and not about_address and turn.conversation.state != "resolved"


def ask_llm(turn, facts, text):
    """Fill in the facts from the LLM. It can never say "yes" for the customer."""
    answer, tokens = llm.classify(text, known_details(turn.ndr))
    turn.conversation.llm_tokens += tokens
    if answer:
        facts.intent = answer["intent"]
        facts.day = llm.day_to_date(answer["day"], turn.now.date())
        facts.slot = None if answer["slot"] == "none" else answer["slot"]


def save_turn(turn):
    conversation = turn.conversation
    reply = [" ".join(turn.texts)] if turn.texts else []
    turn.texts = reply
    with Session() as session:
        row = session.get_one(Conversation, conversation.id)
        for field in ("state", "language", "misunderstood", "outcome", "resolved_at", "llm_tokens"):
            setattr(row, field, getattr(conversation, field))
        row.data = turn.data
        add_messages(session, conversation.id, "agent", reply, turn.clock)
        session.commit()


def decide(turn, facts):
    conversation, data, intent = turn.conversation, turn.data, facts.intent
    state = conversation.state

    if intent == "opt_out":
        return opt_out(turn)
    if intent == "human":
        return hand_to_ops(turn, "customer asked for a person")
    if intent == "abuse":
        data.pop("confirm", None)
        if state in ("collecting", "awaiting_confirm"):
            conversation.state = "closed"
        if data.get("apologised"):
            return None  # one polite closing is enough
        data["apologised"] = True
        return turn.say("abuse")

    if state == "handed_to_ops":
        # The team has it. We only take it back when the customer finally answers after silence or confusion.
        clear = intent in ("reattempt", "address", "prepaid", "rto", "keep", "yes")
        if data.get("ops_reason") not in ("no reply", "not understood") or not clear:
            return turn.say("handoff")
    if state in ("handed_to_ops", "closed"):
        conversation.state = "collecting"
    if state == "resolved":
        return after_resolved(turn, facts)

    if intent == "promise":
        # Forget any open question, so that a later "ok" cannot confirm something by accident.
        data.pop("confirm", None)
        data["asking"], data["want"], conversation.state = "when", None, "collecting"
        return turn.say("no_promise")
    if intent in ("off_topic", "hello", "thanks"):
        if intent != "thanks":
            turn.say("redirect" if intent == "off_topic" else "about_order", **about(turn.ndr, intent))
        return ask_again(turn)

    changed = remember(turn, facts)
    if conversation.state == "awaiting_confirm":
        return answer_to_confirm(turn, facts, changed)
    return collect(turn, facts, changed)


def about(ndr, intent):
    return {"brand": ndr.brand, "item": replies.item_text(ndr)} if intent == "hello" else {}


def remember(turn, facts):
    """Keep every detail the customer gave. Returns True when something is new."""
    data, before = turn.data, dict(turn.data)
    if facts.day:
        data["date"] = facts.day.isoformat()
    if facts.slot:
        data["slot"] = facts.slot
    if facts.intent == "address":
        data["want"] = "address"
        for field in ADDRESS_FIELDS:
            if getattr(facts, field):
                data[field] = getattr(facts, field)
        if facts.bad_pincode:
            data.pop("pincode", None)  # keep the other fields
    elif facts.intent in ("prepaid", "rto"):
        data["want"] = facts.intent
    elif facts.intent == "keep":
        data["want"] = None
    elif facts.intent == "reattempt" and (facts.day or facts.slot):
        # They answered with a day. Follow that, unless a new address is already half given.
        if data.get("want") != "address" or not any(data.get(field) for field in ADDRESS_FIELDS):
            data["want"] = None
    return data != before


def answer_to_confirm(turn, facts, changed):
    data, intent = turn.data, facts.intent
    action = data["confirm"]["action"]
    if intent == "yes" or (action == "rto" and intent == "rto"):  # insisting on a return is a yes
        return carry_out(turn)
    if facts.bad_pincode or changed or intent in ("prepaid", "rto", "keep"):
        data.pop("confirm")
        turn.conversation.state = "collecting"
        return next_step(turn, facts)
    if intent in ("no", "maybe_yes", "address", "reattempt"):
        turn.conversation.misunderstood = 0
        if action == "rto" and intent == "no":  # "no, don't return it"
            data.pop("confirm")
            data["want"], turn.conversation.state = None, "collecting"
            return next_step(turn, facts)
        if intent == "reattempt":  # the same details again, or "deliver it": ask for the yes
            return ask_again(turn)
        return turn.say("what_change")
    return not_understood(turn)


def collect(turn, facts, changed):
    data, intent, asking = turn.data, facts.intent, turn.data.get("asking")
    if asking == "retry" and intent == "no":
        data["want"] = "rto"
    elif asking == "retry" and intent in ("yes", "maybe_yes"):
        data["asking"] = "when"
    elif not changed and intent in ("unknown", "no", "yes", "maybe_yes") and not facts.bad_pincode:
        if intent == "unknown" or asking == "address":
            return not_understood(turn)
        turn.conversation.misunderstood = 0
        if intent == "no" and asking == "when" and not data.get("want"):
            return turn.say("what_change")
        return ask_again(turn)
    return next_step(turn, facts)


def not_understood(turn):
    turn.conversation.misunderstood += 1
    if turn.conversation.misunderstood >= MAX_MISUNDERSTOOD:
        return hand_to_ops(turn, "not understood")
    turn.say("not_clear")
    ask_again(turn)


def ask_again(turn):
    """Repeat the open question. State does not change."""
    data, asking = turn.data, turn.data.get("asking")
    if turn.conversation.state == "resolved":
        return None
    if data.get("confirm"):
        return show_confirm(turn)
    if data.get("want") == "address" or asking == "address":
        return ask_address(turn)
    if asking in ("pay", "retry"):
        return turn.say("ask_" + asking)
    return ask_when(turn)


# ---------- choosing the next step ----------

def next_step(turn, facts=None):
    turn.conversation.misunderstood = 0
    want = turn.data.get("want")
    if want == "rto" and find_reattempt(turn.ndr):
        return hand_to_ops(turn, "wants a return after booking", "change_to_ops")
    if want == "address":
        return address_step(turn, bool(facts and facts.bad_pincode))
    if want == "prepaid":
        return ask_to_confirm(turn, "prepaid", {"mode": "prepaid"})
    if want == "rto":
        return ask_to_confirm(turn, "rto", {"reason": "Customer does not want the order"})
    return when_step(turn)


def when_step(turn):
    data = turn.data
    booked = find_reattempt(turn.ndr)
    if booked:
        same = data.get("date", booked.payload["date"]) == booked.payload["date"] and \
            data.get("slot", booked.payload["slot"]) == booked.payload["slot"]
        if booked.status != "confirmed" or not same:
            return hand_to_ops(turn, "wants a change after booking", "change_to_ops")
        turn.conversation.state = "resolved"
        return turn.say("already_booked", day=turn.day(booked.payload["date"]), slot=turn.slot(booked.payload["slot"]))
    if not data.get("date") or not data.get("slot"):
        return ask_when(turn)
    day, slot, why = nearest_valid(date.fromisoformat(data["date"]), data["slot"], turn.now)
    if why:  # explain, then propose; the customer must still say yes
        turn.say("why_" + why, **({"day": turn.day(day)} if why != "slot_over" else {"day": turn.day(day), "slot": turn.slot(slot)}))
    data["date"], data["slot"] = day.isoformat(), slot
    return ask_to_confirm(turn, "reattempt", {"date": day.isoformat(), "slot": slot, "note": "Booked by the customer in chat"})


def ask_when(turn):
    data = turn.data
    data["asking"] = "when"
    if data.get("date"):
        wanted = date.fromisoformat(data["date"])
        allowed = allowed_days(turn.now)
        if wanted in allowed:
            return turn.say("ask_slot", day=turn.day(wanted))
        # Explain now, so the customer does not choose a time for a day we cannot offer.
        why = "sunday" if wanted.weekday() == 6 and wanted <= turn.now.date() + timedelta(days=3) else "window"
        day = min(allowed, key=lambda d: (abs((d - wanted).days), -d.toordinal()))
        data["date"] = day.isoformat()
        turn.say("why_" + why, day=turn.day(day))
        return turn.say("ask_slot", day=turn.day(day))
    if data.get("slot"):
        return turn.say("ask_date", slot=turn.slot(data["slot"]))
    return turn.say("ask_when")


def allowed_days(now, slot=None):
    """Today to 3 days ahead, never Sunday, and today only while the slot is still open."""
    days = [now.date() + timedelta(days=n) for n in range(4)]
    last_hour = SLOT_ENDS[slot or "evening"]
    return [d for d in days if d.weekday() != 6 and not (d == now.date() and now.hour >= last_hour)]


def nearest_valid(day, slot, now):
    """(day, slot, why it changed). why is None when the request is fine as it is."""
    if day in allowed_days(now, slot):
        return day, slot, None
    today = now.date()
    if day == today and today.weekday() != 6:
        later = [s for s, end in SLOT_ENDS.items() if now.hour < end]
        if later:
            return today, later[0], "slot_over"
    # On a tie, such as Sunday between Saturday and Monday, choose the later day.
    best = min(allowed_days(now, slot), key=lambda d: (abs((d - day).days), -d.toordinal()))
    if day.weekday() == 6 and today <= day <= today + timedelta(days=3):
        return best, slot, "sunday"
    return best, slot, "slot_over" if day == today else "window"


def address_step(turn, bad_pincode=False):
    data = turn.data
    if bad_pincode:
        turn.say("bad_pincode")
    if any(not data.get(field) for field in ADDRESS_FIELDS):
        return ask_address(turn)
    try:
        body = turn.client.get_pincode(data["pincode"])
    except TmsError as error:
        if error.status in (400, 404, 422):
            body = {"serviceable": False}
        else:
            return hand_to_ops(turn, "pincode check failed", "uncertain")
    if not is_serviceable(body):
        data["unserviceable"] = data.get("unserviceable", 0) + 1
        if data["unserviceable"] >= 2:
            return hand_to_ops(turn, "pincode not serviceable")
        turn.say("unserviceable", pincode=data.pop("pincode"))
        data["asking"], data["missing"] = "address", ["pincode"]
        return None
    city = body.get("city") if isinstance(body.get("city"), str) else None
    return ask_to_confirm(turn, "address", {
        "line1": data["line1"], "landmark": data["landmark"],
        "city": city or turn.ndr.raw["address"]["city"], "pincode": data["pincode"]})


def is_serviceable(body):
    # Real answer: {"pincode": "560038", "valid": true, "serviceable": true}.
    # If the field is missing, a 200 answer means yes, and the TMS still checks the write.
    for value in [body] + [v for v in body.values() if isinstance(v, dict)]:
        for name, answer in value.items():
            if "servic" in name.lower():
                return answer if isinstance(answer, bool) else str(answer).lower() in ("true", "yes", "1", "serviceable")
    return True


def ask_address(turn):
    data = turn.data
    data["asking"] = "address"
    data["missing"] = [field for field in ADDRESS_FIELDS if not data.get(field)]
    fields = data["missing"] or list(ADDRESS_FIELDS)
    return turn.say("ask_address", fields=replies.field_list(fields, turn.conversation.language))


# ---------- confirm and write ----------

def ask_to_confirm(turn, action, payload):
    turn.data["confirm"] = {"action": action, "payload": payload}
    turn.data["asking"] = "confirm"
    turn.conversation.state = "awaiting_confirm"
    show_confirm(turn)


def show_confirm(turn):
    action, payload = turn.data["confirm"]["action"], turn.data["confirm"]["payload"]
    if action == "reattempt":
        return turn.say("confirm_reattempt", day=turn.day(payload["date"]), slot=turn.slot(payload["slot"]))
    if action == "address":
        return turn.say("confirm_address", **payload)
    return turn.say("confirm_" + action)


def carry_out(turn):
    """The customer said yes to exactly this action and payload."""
    data, conversation = turn.data, turn.conversation
    confirm = data["confirm"]
    action, payload = confirm["action"], confirm["payload"]
    if action == "reattempt" and nearest_valid(date.fromisoformat(payload["date"]), payload["slot"], turn.now)[2]:
        data.pop("confirm")  # the yes came too late, for example the next day
        return when_step(turn)
    data.pop("confirm")
    data["want"], conversation.misunderstood = None, 0
    status = write_to_tms(turn, action, payload)
    if status == "confirmed":
        return after_confirmed(turn, action, payload)
    if status == "rejected":
        return after_rejected(turn, action)
    if status == "blocked":
        return hand_to_ops(turn, "wants a change after booking", "change_to_ops")
    return hand_to_ops(turn, "TMS write uncertain", "uncertain")


def write_to_tms(turn, action, payload):
    """confirmed, rejected, uncertain or blocked"""
    try:
        write = writes.queue_write(turn.ndr, action, payload, turn.conversation.id, turn.clock)
    except writes.AlreadyBooked:
        return "blocked"
    if write.status == "confirmed" and writes.newer_write_exists(write):
        return "blocked"  # going back to an old address: the same key would do nothing
    return writes.deliver(write.id, turn.client).status


def after_confirmed(turn, action, payload):
    data, conversation = turn.data, turn.conversation
    set_outcome(conversation, action, turn.clock)
    if action == "reattempt":
        conversation.state = "resolved"
        return turn.say("done_reattempt", day=turn.day(payload["date"]), slot=turn.slot(payload["slot"]))
    turn.say("done_" + action)
    if action == "rto" or find_reattempt(turn.ndr):
        conversation.state = "resolved"
        return None
    # Address and prepaid still need a delivery day. We ask; we never choose it.
    conversation.state = "collecting"
    data["asking"] = "when"
    return when_step(turn)


def set_outcome(conversation, action, clock):
    if not (conversation.outcome and action in ("address", "prepaid")):
        conversation.outcome = action
    conversation.resolved_at = conversation.resolved_at or clock.now()


def after_rejected(turn, action):
    data = turn.data
    data["rejected"] = data.get("rejected", 0) + 1
    if action not in ("reattempt", "address") or data["rejected"] >= 2:
        return hand_to_ops(turn, "TMS refused the write")
    turn.conversation.state = "collecting"
    if action == "reattempt":
        data.pop("date", None), data.pop("slot", None)
        turn.say("rejected_date")
        return ask_when(turn)
    for field in ADDRESS_FIELDS:
        data.pop(field, None)
    turn.say("rejected_address")
    return ask_address(turn)


def after_resolved(turn, facts):
    """Changes after a final outcome. A new address is fine; a new day or a return goes to ops."""
    if facts.intent in ("yes", "thanks", "hello", "off_topic", "unknown", "maybe_yes"):
        return turn.say("welcome")
    if facts.intent == "promise":
        return hand_to_ops(turn, "asks for a refund or discount after the outcome")
    if turn.conversation.outcome == "rto":
        return hand_to_ops(turn, "wants a change after the return", "change_to_ops")
    for old in ("date", "slot"):  # compare only with what the customer says now
        turn.data.pop(old, None)
    remember(turn, facts)
    if turn.data.get("want") == "address" or facts.intent == "prepaid":
        turn.conversation.state = "collecting"
        return next_step(turn, facts)
    if facts.intent == "reattempt" and (facts.day or facts.slot):
        return when_step(turn)
    if facts.intent == "keep":
        return turn.say("welcome")
    return hand_to_ops(turn, "wants a change after booking", "change_to_ops")


def opt_out(turn):
    """The one write without a yes. We stop sending even if the TMS is down."""
    with Session() as session:
        session.add(OptOut(tenant_id=turn.ndr.tenant_id, phone_hash=turn.ndr.phone_hash, created_at=turn.clock.now()))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
    turn.data.pop("confirm", None)
    turn.conversation.state = "opted_out"
    write_to_tms(turn, "opt_out", {})
    turn.say("opted_out")


def hand_to_ops(turn, reason, message="handoff"):
    turn.data.pop("confirm", None)
    turn.data["ops_reason"] = reason
    turn.conversation.state = "handed_to_ops"
    turn.conversation.misunderstood = 0
    with Session() as session:
        session.add(Event(ndr_pk=turn.ndr.id, conversation_id=turn.conversation.id, kind="handed_to_ops",
                          detail={"reason": reason}, created_at=turn.clock.now()))
        session.commit()
    turn.say(message)


def find_reattempt(ndr):
    with Session() as session:
        return session.scalar(select(TmsWrite).where(
            TmsWrite.ndr_pk == ndr.id, TmsWrite.action == "reattempt", TmsWrite.status != "rejected"))


def after_late_write(write_id, clock=None):
    """An uncertain write was settled later by the worker. Update the conversation, send nothing."""
    write = writes.load(write_id)
    if write.status != "confirmed" or not write.conversation_id or write.action == "opt_out":
        return
    with lock_for(write.conversation_id), Session() as session:
        conversation = session.get_one(Conversation, write.conversation_id)
        set_outcome(conversation, write.action, clock or Clock())
        waiting = conversation.state == "handed_to_ops" and conversation.data.get("ops_reason") == "TMS write uncertain"
        if waiting and write.action in ("reattempt", "rto") and not conversation.human_takeover:
            conversation.state = "resolved"
        session.commit()


# ---------- actions by the ops team ----------

def set_takeover(conversation_id, on, clock=None):
    """While a person has taken over, the agent stays silent. Returns a note for the screen."""
    clock = clock or Clock()
    with lock_for(conversation_id), Session() as session:
        conversation = session.get_one(Conversation, conversation_id)
        if conversation.state == "opted_out":
            return "The customer opted out. Nothing can be sent."
        conversation.human_takeover = on
        if not on and conversation.state == "handed_to_ops":
            conversation.state = "resolved" if conversation.outcome in ("reattempt", "rto") else "collecting"
        session.add(Event(ndr_pk=conversation.ndr_pk, conversation_id=conversation_id, created_at=clock.now(),
                          kind="ops_took_over" if on else "released_to_agent", detail={}))
        session.commit()
    return ""


def send_as_ops(conversation_id, text, clock=None):
    clock = clock or Clock()
    text = text.replace("\x00", "").strip()[:2000]
    with lock_for(conversation_id), Session() as session:
        conversation = session.get_one(Conversation, conversation_id)
        if conversation.state == "opted_out" or is_opted_out(session, session.get_one(Ndr, conversation.ndr_pk)):
            return "Not sent: the customer opted out."
        if not conversation.human_takeover:
            return "Not sent: take over the conversation first."
        if text:
            add_messages(session, conversation_id, "ops", [text], clock)
            session.commit()
    return ""


def finish_as_ops(conversation_id, action, fields, client):
    """Ops finishes an outcome by hand. It uses the same safe writes as the agent."""
    with lock_for(conversation_id):
        with Session() as session:
            conversation = session.get_one(Conversation, conversation_id)
            ndr = session.get_one(Ndr, conversation.ndr_pk)
        turn = Turn(conversation, ndr, client, client.clock)
        payload, problem = ops_payload(turn, action, fields)
        if problem:
            return problem
        status = write_to_tms(turn, action, payload)
        with Session() as session:
            row = session.get_one(Conversation, conversation_id)
            if status == "confirmed":
                set_outcome(row, action, client.clock)
                if action in ("reattempt", "rto"):
                    row.state = "resolved"
                row.data = {k: v for k, v in row.data.items() if k != "confirm"}
            session.add(Event(ndr_pk=ndr.id, conversation_id=conversation_id, kind="ops_finished", created_at=client.clock.now(),
                              detail={"action": action, "result": status}))
            session.commit()
    return {"confirmed": "Saved in the TMS.", "uncertain": "The TMS did not answer. We keep trying with the same key.",
            "rejected": "The TMS refused this.", "blocked": "Not sent: this order already has a re-attempt or a newer change."}[status]


def ops_payload(turn, action, fields):
    """(payload, problem)"""
    if turn.conversation.state == "opted_out":
        return None, "The customer opted out. Nothing was sent."
    if action == "reattempt":
        try:
            day = date.fromisoformat(fields["date"])
        except ValueError:
            return None, "Choose a day."
        if fields["slot"] not in SLOT_ENDS or nearest_valid(day, fields["slot"], turn.now)[2]:
            return None, "That day or time is not allowed."
        return {"date": day.isoformat(), "slot": fields["slot"], "note": "Booked by the ops team"}, ""
    if action == "address":
        if not fields["line1"] or not fields["landmark"] or not re.fullmatch(r"[1-9]\d{5}", fields["pincode"]):
            return None, "House, landmark and a 6-digit pincode are needed."
        try:
            body = turn.client.get_pincode(fields["pincode"])
        except TmsError:
            return None, "The pincode could not be checked. Nothing was sent."
        if not is_serviceable(body):
            return None, "We do not deliver to that pincode."
        city = body.get("city") if isinstance(body.get("city"), str) else None
        return {"line1": fields["line1"], "landmark": fields["landmark"],
                "city": city or turn.ndr.raw["address"]["city"], "pincode": fields["pincode"]}, ""
    if action == "prepaid":
        return {"mode": "prepaid"}, ""
    if action == "rto":
        if find_reattempt(turn.ndr):
            return None, "This order already has a re-attempt. Nothing was sent."
        return {"reason": "Customer does not want the order"}, ""
    return None, "Unknown action."
