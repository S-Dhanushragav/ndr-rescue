"""A pretend TMS that runs in memory and can fail on demand.

Request formats follow the TMS docs, NDR records follow the pilot pack. Reply formats for
shipments, pincodes and writes are GUESSES until the real sandbox is probed.
"""
import json
import threading
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from app.demo_tms import timeline_entry
from app.tms_client import RateLimiter, TmsClient

IST = ZoneInfo("Asia/Kolkata")


class FakeClock:
    """Time moves only when somebody sleeps."""

    def __init__(self, start=datetime(2026, 12, 29, 5, 0, tzinfo=timezone.utc)):  # Tuesday 10:30 IST
        self.time = start
        self.lock = threading.Lock()

    def now(self):
        return self.time

    def sleep(self, seconds):
        with self.lock:
            self.time += timedelta(seconds=seconds)


class FakeTms:
    def __init__(self, clock):
        self.clock = clock
        self.lock = threading.Lock()
        self.limiter = RateLimiter()
        self.ndrs = {}       # api key -> list of NDRs
        self.done = []       # writes really carried out: (api key, awb, action, body)
        self.answers = {}    # (api key, idempotency key) -> reply already given
        self.requests = []   # every request: (time, api key, method, path, idempotency key)
        self.faults = []     # used up one by one: (text in the URL, kind, value)
        self.bad_pincodes = {"999999"}

    # ----- set up -----
    def add_ndr(self, api_key="key-a", **changes):
        rows = self.ndrs.setdefault(api_key, [])
        number = len(rows) + 1
        ndr = {
            "ndr_id": f"NDR-{api_key}-{number}", "awb": f"AWB-{api_key}-{number}", "brand": "Plum",
            "reason_code": "CUSTOMER_NOT_REACHABLE", "courier_remark": "No answer", "attempt_no": 1,
            "attempted_at": "2026-12-29T03:00:00.000Z", "payment_mode": "COD", "cod_amount": 499,
            "customer": {"name": "Test Customer", "phone": f"+9190000{number:05d}", "preferred_language": "en"},
            "address": {"line1": "Flat 1, Test Road", "city": "Mumbai", "pincode": "400013"},
            "items": [{"sku": "SKU1", "name": "Kurta", "qty": 1}],
        }
        ndr.update(changes)
        rows.append(ndr)
        return ndr

    def fail(self, where, kind, value=None, times=1):
        """kind: 500_before, 500_after, timeout_after or 429."""
        self.faults += [(where, kind, value)] * times

    def client(self, api_key="key-a"):
        http = httpx.Client(transport=httpx.MockTransport(self.handle))
        return TmsClient(api_key, http=http, clock=self.clock, limiter=self.limiter)

    def done_actions(self, action):
        return [write for write in self.done if write[2] == action]

    def keys_sent(self):
        return [request[4] for request in self.requests if request[2] == "POST"]

    # ----- answer requests -----
    def handle(self, request):
        with self.lock:
            api_key = request.headers["Authorization"].removeprefix("Bearer ")
            idem = request.headers.get("Idempotency-Key")
            path = request.url.path
            self.requests.append((self.clock.now().timestamp(), api_key, request.method, path, idem))
            kind, value = self.next_fault(str(request.url))
            if kind == "429":
                return httpx.Response(429, headers={"Retry-After": str(value)}, json=error("RATE_LIMITED"))
            if kind == "500_before":
                return httpx.Response(500, json=error("INTERNAL"))
            if request.method == "POST":
                status, body = self.write(api_key, path, json.loads(request.content), idem)
            else:
                status, body = self.read(api_key, path, request.url.params)
            if kind == "500_after":
                return httpx.Response(500, json=error("INTERNAL"))
            if kind == "timeout_after":
                raise httpx.ReadTimeout("fake timeout", request=request)
            return httpx.Response(status, json=body)

    def next_fault(self, url):
        for index, (where, kind, value) in enumerate(self.faults):
            if where in url:
                del self.faults[index]
                return kind, value
        return None, None

    def read(self, api_key, path, params):
        rows = self.ndrs.get(api_key, [])
        if path == "/v1/ndr":
            if "awb" in params:
                rows = [row for row in rows if row["awb"] == params["awb"]]
            page, size = int(params.get("page", 1)), int(params.get("per_page", 50))
            more = page * size < len(rows)
            return 200, {"data": rows[(page - 1) * size:page * size], "next_page": page + 1 if more else None}
        if path.startswith("/v1/pincodes/"):
            pincode = path.split("/")[-1]
            if len(pincode) != 6 or not pincode.isdigit():
                return 200, {"pincode": pincode, "valid": False, "serviceable": False}
            return 200, {"pincode": pincode, "valid": True, "serviceable": pincode not in self.bad_pincodes}
        awb = path.split("/")[-1]
        if not any(row["awb"] == awb for row in rows):
            return 404, error("NOT_FOUND")
        timeline = [timeline_entry(action, body) for key, a, action, body in self.done if (key, a) == (api_key, awb)]
        return 200, {"awb": awb, "status": "ndr", "timeline": timeline}

    def write(self, api_key, path, body, idem):
        if idem and (api_key, idem) in self.answers:
            return self.answers[(api_key, idem)]  # the real TMS replays even if the body is different
        _, _, _, awb, action = path.split("/")
        reply = 200, {"ok": True}
        if action == "reattempt" and not self.date_allowed(body["date"]):
            reply = 422, error("BAD_DATE")
        elif action == "address" and body["pincode"] in self.bad_pincodes:
            reply = 422, error("NOT_SERVICEABLE")
        else:
            # Like the real story: a second re-attempt with a new key IS booked twice.
            self.done.append((api_key, awb, action, body))
        if idem:
            self.answers[(api_key, idem)] = reply
        return reply

    def date_allowed(self, value):
        today = self.clock.now().astimezone(IST).date()
        day = date.fromisoformat(value)
        return today <= day <= today + timedelta(days=3) and day.weekday() != 6


def error(code):
    return {"error": {"code": code, "message": code}}
