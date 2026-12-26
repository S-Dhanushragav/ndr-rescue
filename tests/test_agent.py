import threading

import pytest
from sqlalchemy import select

from app import agent, models, replies, writes
from app.understand import understand
from tests.helpers import Chat


def test_opening_uses_the_preferred_language(tms):
    text = Chat(tms, customer={"name": "A", "phone": "+91900001", "preferred_language": "ta"}).opening[0]
    assert "Plum" in text and "Kurta" in text and "வணக்கம்" in text and "Hello" not in text


@pytest.mark.parametrize("city,second", [("Mumbai", "नमस्ते"), ("Chennai", "வணக்கம்"), ("Coimbatore", "வணக்கம்")])
def test_unknown_language_opens_in_two_languages(tms, city, second):
    chat = Chat(tms, customer={"name": "A", "phone": "+91900001", "preferred_language": None},
                address={"line1": "x", "city": city, "pincode": "400001"})
    assert "Hello" in chat.opening[0] and second in chat.opening[0]


def test_same_ndr_never_gets_two_conversations(tms):
    chat = Chat(tms)
    again, texts = agent.start_conversation(chat.ndr, "eval", tms.clock)
    assert again.id == chat.id and texts == []


def test_sunday_is_explained_and_needs_a_new_yes(tms):
    chat = Chat(tms)
    tms.clock.sleep(3 * 86400)  # Friday 1 January
    reply = chat.say("Sunday morning")
    assert "Sunday" in reply and "Monday, 4 Jan" in reply and "YES" in reply
    assert chat.writes == []


def test_today_with_a_past_slot_offers_a_later_one(tms):
    chat = Chat(tms)
    tms.clock.sleep(3 * 3600)  # 13:30 IST
    assert "afternoon" in chat.say("today morning")
    chat.say("yes")
    assert chat.writes[0][1]["slot"] == "afternoon"


def test_after_address_we_ask_for_a_slot_and_never_choose(tms):
    chat = Chat(tms, reason_code="ADDRESS_ISSUE")
    reply = chat.say("Flat 3, Lake Road, near Bank, 400050", "yes")
    assert "updated" in reply and "Which day" in reply
    assert [action for action, _ in chat.writes] == ["address"]
    chat.say("tomorrow evening", "yes")
    assert chat.row.outcome == "reattempt" and chat.state == "resolved"


def test_pincode_is_checked_before_the_address_is_written(tms):
    Chat(tms, reason_code="ADDRESS_ISSUE").say("Flat 3, Lake Road, near Bank, 400050", "yes")
    paths = [request[3] for request in tms.requests]
    assert paths.index("/v1/pincodes/400050") < next(i for i, p in enumerate(paths) if p.endswith("/address"))


def test_uncertain_write_is_never_called_booked(tms):
    chat = Chat(tms)
    tms.fail("/reattempt", "500_before", times=4)
    reply = chat.say("tomorrow evening", "yes")
    assert "noted" in reply and "booked" not in reply.lower()
    assert chat.state == "handed_to_ops" and chat.row.outcome is None

    tms.clock.sleep(3600)
    writes.resume_writes(lambda tenant: tms.client(), tms.clock, on_done=agent.after_late_write)
    assert chat.row.outcome == "reattempt" and chat.state == "resolved"
    assert len(chat.writes) == 1


def test_lost_response_is_booked_once(tms):
    chat = Chat(tms)
    tms.fail("/reattempt", "timeout_after", times=2)
    assert "booked" in chat.say("tomorrow evening", "yes")
    assert len(chat.writes) == 1


def test_two_yes_at_once_book_once(tms):
    chat = Chat(tms)
    chat.say("tomorrow evening")
    threads = [threading.Thread(target=chat.say, args=("yes",)) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(chat.writes) == 1


def test_yes_a_day_later_is_checked_again(tms):
    chat = Chat(tms)
    chat.say("today evening")
    tms.clock.sleep(86400)
    chat.say("yes")
    assert chat.writes == [] and chat.state == "awaiting_confirm"


def test_stop_blocks_other_shipments_of_the_same_phone_and_tenant(tms):
    chat = Chat(tms)
    assert chat.say("STOP") and chat.say("hello?") == ""
    same_phone = {"customer": chat.ndr.raw["customer"]}
    assert Chat(tms, **same_phone).opening == []
    assert Chat(tms, api_key="key-b", **same_phone).opening != []


def test_stop_on_one_sandbox_test_ndr_does_not_silence_the_next(tms):
    shared = {"customer": {"name": "Kavya Sharma", "phone": "9167021521", "preferred_language": "en"}}
    first = Chat(tms, awb="DLVS00000001", **shared)
    assert first.say("STOP") and first.say("hello?") == ""
    assert Chat(tms, awb="DLVS00000002", **shared).opening != []


def test_stop_works_even_when_the_tms_is_down(tms):
    chat = Chat(tms)
    tms.fail("/opt-out", "500_before", times=50)
    assert "not receive any more" in chat.say("STOP")
    assert chat.say("yes") == ""


def test_takeover_silences_the_agent_but_stop_still_works(tms):
    chat = Chat(tms)
    with models.Session() as session:
        session.get_one(models.Conversation, chat.id).human_takeover = True
        session.commit()
    assert chat.say("tomorrow evening") == ""
    assert chat.say("STOP") != "" and chat.state == "opted_out"


def test_going_back_to_an_old_address_goes_to_ops(tms):
    chat = Chat(tms, reason_code="ADDRESS_ISSUE")
    first, second = "Flat 3, Lake Road, near Bank, 400050", "Flat 9, Hill Road, near School, 400051"
    chat.say(first, "yes", second, "yes", first, "yes")
    assert chat.state == "handed_to_ops"
    assert [body["pincode"] for _, body in chat.writes] == ["400050", "400051"]


def test_rejected_address_is_asked_again(tms):
    chat = Chat(tms, reason_code="ADDRESS_ISSUE")
    chat.say("Flat 3, Lake Road, near Bank, 400050")
    tms.bad_pincodes.add("400050")  # the pincode check passed, but the write is refused
    assert "could not accept" in chat.say("yes")
    assert chat.state == "collecting"


def test_pincode_service_down_is_not_a_promise(tms):
    chat = Chat(tms, reason_code="ADDRESS_ISSUE")
    tms.fail("/v1/pincodes", "500_before", times=10)
    assert "noted" in chat.say("Flat 3, Lake Road, near Bank, 400050")
    assert chat.writes == [] and chat.state == "handed_to_ops"


def test_every_text_exists_in_every_language():
    for key, texts in replies.TEXTS.items():
        assert set(texts) == {"en", "hinglish", "hi", "ta"}, key
        fields = [sorted(part.split("}")[0] for part in text.split("{")[1:]) for text in texts.values()]
        assert all(set(f) <= set(fields[0]) | {"slot"} for f in fields), key


def test_no_template_promises_money_or_contains_a_link():
    for texts in list(replies.TEXTS.values()) + [replies.OPENING]:
        assert not any("http" in text or "%" in text for text in texts.values())


def test_customer_text_cannot_break_the_database(tms):
    assert Chat(tms).say("tomorrow\x00 evening' OR 1=1 -- {brand} %s")


def test_conversation_events_have_the_ops_reason(tms):
    chat = Chat(tms)
    chat.say("call me")
    with models.Session() as session:
        event = session.scalar(select(models.Event).where(models.Event.kind == "handed_to_ops"))
    assert event.detail["reason"] == "customer asked for a person"


def test_longer_tamil_phrase_wins(clock):
    today = clock.now().date()
    assert (understand("நாளை மறுநாள்", today).day - today).days == 2
    assert (understand("நாளை", today).day - today).days == 1
