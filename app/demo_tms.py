"""A simulated TMS for the live demo, used only while there is no real TMS key.

It runs in memory inside the app. The test hooks never use it: they always call the real TMS.
Every page says "Demo mode" while it is on.
"""
import json
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx

from app.tms_client import TmsClient

DEMO_KEY = "demo-simulated-tms"  # not a secret: it only names the simulated tenant
UNSERVED = "999999"
SAMPLES = [  # invented customers: brand, item, reason, language, city, pincode
    ("Plum", "Face Wash", "CUSTOMER_NOT_REACHABLE", "en", "Bengaluru", "560038"),
    ("boAt", "Earphones", "COD_NOT_READY", "hi", "Lucknow", "226010"),
    ("Mamaearth", "Shampoo", "ADDRESS_ISSUE", "ta", "Chennai", "600020"),
    ("Snitch", "Shirt", "CUSTOMER_REFUSED", None, "Mumbai", "400021"),
    ("Wakefit", "Pillow", "FUTURE_DELIVERY_REQUESTED", None, "Coimbatore", "641012"),
    ("Bewakoof", "T-shirt", "ADDRESS_ISSUE", "hi", "Patna", "800012"),
]


def make_ndr(number, brand, item, reason, language, city, pincode, name="Demo Customer"):
    return {
        "ndr_id": f"NDRDEMO{number}", "awb": f"DEMO{number}", "brand": brand, "reason_code": reason,
        "courier_remark": "Simulated failed delivery", "attempt_no": 1,
        "attempted_at": datetime.now(timezone.utc).isoformat(), "payment_mode": "COD", "cod_amount": 499,
        "customer": {"name": name, "phone": f"+910000{number[-6:]:0>6}", "preferred_language": language},
        "address": {"line1": "Demo address", "city": city, "pincode": pincode},
        "items": [{"sku": "DEMO", "name": item, "qty": 1}],
    }


def timeline_entry(action, body):
    """The same event names and texts as the real TMS, see docs/tms_findings.md."""
    if action == "reattempt":
        note = f": {body['note']}" if body.get("note") else ""
        return {"event": "REATTEMPT_SCHEDULED", "detail": f"{body['date']} {body['slot']}{note}"}
    if action == "address":
        return {"event": "ADDRESS_UPDATED", "detail": f"{body['line1']}, {body['pincode']}"}
    if action == "rto":
        return {"event": "RTO_CONFIRMED", "detail": body.get("reason", "")}
    return {"event": {"payment-mode": "PAYMENT_LINK_SENT", "opt-out": "CUSTOMER_OPTED_OUT"}[action], "detail": ""}


class DemoTms:
    def __init__(self):
        self.answers = {}        # idempotency key -> answer already given
        self.timelines = {}      # awb -> writes carried out
        self.lose_answer = set()  # awbs whose next write is done, but whose answer gets lost

    def handle(self, request):
        path, parts = request.url.path, request.url.path.strip("/").split("/")
        if request.method == "GET":
            return self.read(parts, request.url.params)
        body = json.loads(request.content or b"{}")
        if path == "/v1/sandbox/ndr":
            sample = next(s for s in SAMPLES if s[2] == body["reason_code"])
            number = str(uuid.uuid4().int)[:9]
            return httpx.Response(201, json=make_ndr(number, *sample[:3], body["language"], *sample[4:]))
        return self.write(parts[2], parts[3], body, request)

    def read(self, parts, params):
        if parts[1] == "ndr":
            rows = [make_ndr(f"00000{n}", *sample) for n, sample in enumerate(SAMPLES, start=1)]
            return httpx.Response(200, json={"ndrs": rows, "next_page": None})
        if parts[1] == "pincodes":
            return httpx.Response(200, json={"pincode": parts[2], "serviceable": parts[2] != UNSERVED})
        return httpx.Response(200, json={"awb": parts[2], "status": "ndr", "timeline": self.timelines.get(parts[2], [])})

    def write(self, awb, action, body, request):
        key = request.headers.get("Idempotency-Key")
        if key in self.answers:
            return httpx.Response(200, json=self.answers[key])  # already done, so not done again
        self.answers[key] = {"ok": True}
        self.timelines.setdefault(awb, []).append(timeline_entry(action, body))
        if awb in self.lose_answer:
            self.lose_answer.discard(awb)
            raise httpx.ReadTimeout("simulated lost answer", request=request)
        return httpx.Response(200, json=self.answers[key])


DEMO = DemoTms()
DEMO_HTTP = httpx.Client(transport=httpx.MockTransport(DEMO.handle))


def client_for(api_key):
    """The simulated TMS for the demo tenant, the real TMS for every other key."""
    return TmsClient(api_key, http=DEMO_HTTP) if api_key == DEMO_KEY else TmsClient(api_key)
