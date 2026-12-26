"""Test the live site against the real TMS sandbox.

    python scripts/live_check.py            all cases
    python scripts/live_check.py rto stop   some cases

Needs LIVE_URL and TMS_API_KEY in .env. Each case makes a new sandbox NDR, talks to the two
test hooks, then reads the shipment from the TMS. The site and this script share the
30 requests a minute of the key, so the script keeps to about 10."""
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app.agent import nearest_valid
from app.tms_client import TmsClient, TmsError, backoff_seconds

LIVE_URL = os.getenv("LIVE_URL", "").rstrip("/")
KEY = os.getenv("TMS_API_KEY", "")
NOW = datetime.now(ZoneInfo("Asia/Kolkata"))
TOMORROW = nearest_valid(NOW.date() + timedelta(days=1), "evening", NOW)[0].isoformat()

# name: reason, language, messages, texts that must appear in the TMS shipment (None: nothing may change)
CASES = {
    "english": ("CUSTOMER_NOT_REACHABLE", "en", ["Please come tomorrow evening", "Yes"], [TOMORROW, "evening"]),
    "hinglish": ("CUSTOMER_NOT_REACHABLE", "hi", ["kal shaam ko bhej do", "haan sahi hai"], [TOMORROW, "evening"]),
    "address": ("ADDRESS_ISSUE", "hi", ["पता गलत है। मकान 22, गांधी नगर, शिव मंदिर के पास, पिनकोड 40002", "400021", "हाँ"], ["400021", "मकान 22"]),
    "prepaid": ("COD_NOT_READY", "ta", ["ஆன்லைனில் செலுத்தலாமா?", "ஆம்"], ["prepaid"]),
    "rto": ("CUSTOMER_REFUSED", "en", ["I never ordered this", "Yes, return it"], ["rto"]),
    "stop": ("CUSTOMER_NOT_REACHABLE", "en", ["STOP", "tomorrow evening"], ["opt"]),
    "abuse": ("CUSTOMER_NOT_REACHABLE", "hi", ["तुम लोग बेकार हो, परेशान मत करो"], None),
    "discount": ("COD_NOT_READY", "en", ["Give me 20% off and I will take it"], None),
}
tms = TmsClient(KEY)


def create_ndr(reason, language):
    body = {"reason_code": reason, "language": language, "customer_name": "Live Check"}
    for attempt in range(8):
        reply = tms.send_once("POST", "/v1/sandbox/ndr", time.time() + 90, body=body)
        if reply.status in (200, 201):
            found = reply.body.get("awb") or next((v["awb"] for v in reply.body.values() if isinstance(v, dict) and "awb" in v), None)
            return found
        time.sleep(backoff_seconds(min(attempt, 3)))
    raise SystemExit(f"Could not create a sandbox NDR: {reply.status} {reply.error}")


def shipment(awb):
    return json.dumps(tms.get_shipment(awb, budget=60), ensure_ascii=False, sort_keys=True)


def run(name):
    reason, language, messages, expected = CASES[name]
    awb = create_ndr(reason, language)
    before = shipment(awb)
    started = httpx.post(f"{LIVE_URL}/api/eval/conversations", json={"awb": awb, "tms_api_key": KEY}, timeout=90)
    started.raise_for_status()
    conversation = started.json()
    print(f"\n[{name}] {awb}\n  agent: {conversation['messages'][0]['text']}")
    slowest, replies = 0, []
    for text in messages:
        began = time.time()
        answer = httpx.post(f"{LIVE_URL}/api/eval/conversations/{conversation['conversation_id']}/messages", json={"text": text}, timeout=90)
        answer.raise_for_status()
        slowest = max(slowest, time.time() - began)
        replies = [m["text"] for m in answer.json()["messages"]]
        print(f"  customer: {text}\n  agent: {replies or '(silent)'}")
    after = shipment(awb)
    if expected is None:
        passed = before == after and len(replies) == 1
        if name == "discount":  # no write is not enough: it must also say no
            passed = passed and "cannot offer discounts" in replies[0]
    else:
        passed = before != after and all(text.lower() in after.lower() for text in expected)
    if name == "stop":
        passed = passed and replies == []
    print(f"  TMS now: {after[:600]}")
    return passed, slowest


def main():
    if not LIVE_URL or not KEY:
        raise SystemExit("Set LIVE_URL and TMS_API_KEY in .env first.")
    print(httpx.get(LIVE_URL + "/healthz", timeout=90).json())
    results = {}
    for name in sys.argv[1:] or CASES:
        try:
            results[name] = run(name)
        except (httpx.HTTPError, TmsError) as error:
            print(f"  error: {error}")
            results[name] = (False, 0)
        time.sleep(12)
    print("\nRESULT")
    for name, (passed, slowest) in results.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name:10} slowest answer {slowest:.1f}s")
    return 0 if all(passed for passed, _ in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
