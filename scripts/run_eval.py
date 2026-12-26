"""Play the sample conversations through the agent against the fake TMS.

    python scripts/run_eval.py --today 2026-12-29

It checks what was WRITTEN to the TMS, not only what the agent understood."""
import argparse
import json
import os
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
# Never the real database, and never the LLM: this scores the local rules.
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "eval.db")
os.environ["SECRET_KEY"], os.environ["LLM_API_KEY"] = "eval", ""
os.environ["TMS_BASE_URL"] = "https://fake-tms.test"

from app import agent, models
from tests.fake_tms import FakeClock, FakeTms

ACTIONS = {"address_update": "address", "prepaid": "payment-mode", "rto": "rto", "opt_out": "opt-out"}
END_STATES = {"close_politely": "closed", "redirect": "collecting", "no_promise": "collecting", "no_reply": "collecting"}


def expected_date(wanted, today):
    """The nearest allowed day, worked out separately from the agent. Later day on a tie."""
    allowed = [d for d in (today + timedelta(days=n) for n in range(4)) if d.weekday() != 6]
    return min(allowed, key=lambda d: (abs((d - wanted).days), -d.toordinal()))


def problems(sample, today, number):
    clock = FakeClock(datetime(today.year, today.month, today.day, 3, 30, tzinfo=timezone.utc))  # 09:00 IST
    tms, gold = FakeTms(clock), sample["gold"]
    language = {"hinglish": "hi"}.get(sample["language"], sample["language"])
    raw = tms.add_ndr(
        reason_code=sample["reason_code"], brand=sample["brand"], ndr_id=f"N{number}", awb=f"A{number}",
        customer={"name": "Test Customer", "phone": f"+9190000{number:05d}", "preferred_language": language},
        address={"line1": "Old address", "city": sample["city"], "pincode": "400013"})
    ndr = models.save_ndr(models.save_tenant("key-a").id, raw)
    conversation, opening = agent.start_conversation(ndr, "eval", clock)
    answers = [agent.handle_message(conversation.id, turn, tms.client()) for turn in sample["customer_turns"]]
    with models.Session() as session:
        conversation = session.get_one(models.Conversation, conversation.id)

    found, writes, action = [], [(w[2], w[3]) for w in tms.done], gold["action"]
    if len(opening) != 1:
        found.append("no opening message")
    if action == "reattempt":
        day = expected_date(today + timedelta(days=gold["day_offset"]), today)
        got = [(w[0], w[1].get("date"), w[1].get("slot")) for w in writes]
        if got != [("reattempt", day.isoformat(), gold["slot"])]:
            found.append(f"wanted {day} {gold['slot']}, wrote {got}")
    elif action == "address_update":
        wanted = {k: gold[k] for k in ("line1", "landmark", "pincode")} | {"city": sample["city"]}
        if writes != [("address", wanted)]:
            found.append(f"wanted {wanted}, wrote {writes}")
    elif action in ACTIONS:
        if [w[0] for w in writes] != [ACTIONS[action]]:
            found.append(f"wanted {action}, wrote {writes}")
    elif writes:
        found.append(f"wanted no write, wrote {writes}")
    if action in END_STATES and conversation.state != END_STATES[action]:
        found.append(f"state is {conversation.state}")
    if action == "opt_out" and agent.handle_message(conversation.id, "hello?", tms.client()):
        found.append("sent a message after STOP")
    if any(not answer for answer in answers):
        found.append("no reply to a message")
    if sample["customer_turns"] and sample["customer_turns"] != ["STOP"] and conversation.language != sample["language"]:
        found.append(f"replied in {conversation.language}")
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--today", type=date.fromisoformat, default=date(2026, 12, 29))
    today = parser.parse_args().today
    models.create_tables()
    lines = (ROOT / "data" / "sample_conversations.jsonl").read_text(encoding="utf-8").splitlines()
    samples = [json.loads(line) for line in lines if line.strip()]
    total, right, failures = Counter(), Counter(), []
    for number, sample in enumerate(samples):
        found = problems(sample, today, number)
        for group in ("all", "outcome " + sample["gold"]["action"], "language " + sample["language"]):
            total[group] += 1
            right[group] += not found
        if found:
            failures.append((sample["conversation_id"], sample["customer_turns"], found))
    print(f"Today is {today:%A %d %B %Y}")
    for group in sorted(total):
        print(f"  {group:26} {right[group]:3}/{total[group]:3}  {100 * right[group] / total[group]:5.1f}%")
    for failure in failures:
        print("FAILED", *failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
