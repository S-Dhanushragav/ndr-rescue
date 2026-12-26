import json

import httpx
import pytest

from app import llm
from app.masking import mask
from tests.helpers import Chat

PERSON = {"name": "Asha Verma", "phone": "+919812345678", "preferred_language": "en"}
HOME = {"line1": "Flat 7, Palm Heights", "city": "Mumbai", "pincode": "400013"}


@pytest.fixture
def gemini(monkeypatch):
    """A pretend LLM. Set .answer or .fail; read .sent."""
    class Fake:
        answer, fail, sent = {"intent": "unknown", "day": "none", "slot": "none"}, None, []

    fake = Fake()
    fake.sent = []

    def handle(request):
        fake.sent.append(request)
        if fake.fail == "timeout":
            raise httpx.ReadTimeout("slow", request=request)
        if fake.fail:
            return httpx.Response(200, text=fake.fail)
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": json.dumps(fake.answer)}]}}],
            "usageMetadata": {"totalTokenCount": 321}})

    monkeypatch.setenv("LLM_API_KEY", "llm-secret")
    monkeypatch.setattr(llm, "HTTP", httpx.Client(transport=httpx.MockTransport(handle)))
    return fake


def test_no_personal_details_are_sent(tms, gemini):
    chat = Chat(tms, customer=PERSON, address=HOME)
    chat.say("Asha here, hmm my number 98123 45678 mail asha@mail.com, Palm Heights zzz")
    chat.say("asha verma speaking, whatever works, +91 98123-45678")
    sent = " ".join(request.content.decode() for request in gemini.sent) + " ".join(str(r.url) for r in gemini.sent)
    assert gemini.sent
    for secret in ("asha", "verma", "98123", "45678", "400013", "palm", "mail.com", "llm-secret", chat.ndr.awb.lower()):
        assert secret not in sent.lower(), secret


@pytest.mark.parametrize("text", ["Flat 7, Palm Heights, 400013", "near the old temple", "B wing third left"])
def test_address_messages_never_reach_the_llm(tms, gemini, text):
    Chat(tms, reason_code="ADDRESS_ISSUE").say(text)
    assert gemini.sent == []


def test_llm_is_used_only_when_rules_fail(tms, gemini):
    chat = Chat(tms)
    chat.say("tomorrow evening", "yes")
    assert gemini.sent == []


def test_llm_answer_still_needs_a_yes(tms, gemini):
    gemini.answer = {"intent": "reattempt", "day": "tomorrow", "slot": "evening"}
    chat = Chat(tms)
    assert "YES" in chat.say("whenever the sun has gone down on the following date")
    assert chat.writes == [] and chat.row.llm_tokens == 321


@pytest.mark.parametrize("fail", ["timeout", "not json", '{"candidates": []}',
                                  '{"candidates":[{"content":{"parts":[{"text":"{\\"intent\\":\\"give_refund\\",\\"day\\":\\"none\\",\\"slot\\":\\"none\\"}"}]}}]}'])
def test_llm_trouble_means_a_clarifying_question(tms, gemini, fail):
    gemini.fail = fail
    chat = Chat(tms)
    assert "did not understand" in chat.say("blue sideways lamp")
    chat.say("tomorrow evening", "yes")
    assert len(chat.writes) == 1


def test_mask():
    text = mask("Call Asha on +91 98123 45678 or a.b@x.co, pin 560 038, order 12345", ["Asha Verma"])
    assert text == "Call [hidden] on [phone] or [email], pin [number], order [number]"
