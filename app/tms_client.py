import random
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from app.config import TMS_BASE_URL

TIMEOUT_SECONDS = 8
WINDOW_SECONDS = 60
CUSTOMER_LIMIT = 28  # the TMS allows 30 a minute; keep 2 spare for timing differences
POLLING_LIMIT = 18   # polling stops here, so customer writes always have room


class Clock:
    """Real time. Tests pass a fake one, so they never really wait."""

    def now(self):
        return datetime.now(timezone.utc)

    def sleep(self, seconds):
        time.sleep(seconds)


class TmsError(Exception):
    """A read failed. status is None when there was no answer at all."""

    def __init__(self, status, message=""):
        super().__init__(f"TMS error {status}: {message}")
        self.status = status


@dataclass
class Reply:
    status: int | None  # None: no answer (timeout, dropped connection or no rate-limit slot)
    body: dict
    error: str = ""


class RateLimiter:
    """At most N requests in any 60 seconds, counted separately for each API key."""

    def __init__(self):
        self.lock = threading.Lock()
        self.sent = defaultdict(deque)  # api key -> times of recent requests
        self.blocked_until = defaultdict(float)  # api key -> set by a 429

    def wait_for_slot(self, api_key, clock, deadline, polling=False):
        """Wait until a request is allowed. False if that would pass the deadline."""
        limit = POLLING_LIMIT if polling else CUSTOMER_LIMIT
        while True:
            with self.lock:
                now = clock.now().timestamp()
                sent = self.sent[api_key]
                while sent and sent[0] <= now - WINDOW_SECONDS:
                    sent.popleft()
                wait = self.blocked_until[api_key] - now
                if len(sent) >= limit:
                    wait = max(wait, sent[-limit] + WINDOW_SECONDS - now)
                if wait <= 0:
                    sent.append(now)
                    return True
            if now + wait > deadline:
                return False
            clock.sleep(wait + 0.01)

    def block(self, api_key, clock, seconds):
        with self.lock:
            until = clock.now().timestamp() + seconds
            self.blocked_until[api_key] = max(self.blocked_until[api_key], until)


LIMITER = RateLimiter()  # shared by every client in this process
HTTP = httpx.Client(timeout=TIMEOUT_SECONDS)


def backoff_seconds(attempt):
    """About 0.5s, 1s, 2s, 4s, plus a random part so that clients do not retry together."""
    return 0.5 * 2 ** attempt + random.random() * 0.5


def retry_after_seconds(response):
    try:
        return max(1.0, float(response.headers.get("Retry-After", "")))
    except ValueError:
        return 5.0


class TmsClient:
    def __init__(self, api_key, http=None, clock=None, limiter=None):
        self.api_key = api_key
        self.http = http or HTTP
        self.clock = clock or Clock()
        self.limiter = limiter or LIMITER

    def send_once(self, method, path, deadline, body=None, params=None, idempotency_key=None, polling=False):
        """One HTTP request, no retry. Never raises for network trouble."""
        if not self.limiter.wait_for_slot(self.api_key, self.clock, deadline, polling):
            return Reply(None, {}, "no rate-limit slot in time")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            response = self.http.request(method, TMS_BASE_URL + path, json=body, params=params, headers=headers)
        except httpx.HTTPError as error:
            return Reply(None, {}, type(error).__name__)
        if response.status_code == 429:
            self.limiter.block(self.api_key, self.clock, retry_after_seconds(response))
        try:
            data = response.json()
        except ValueError:
            data = {}
        data = data if isinstance(data, dict) else {"data": data}
        error = data.get("error") or {}
        code = error.get("code", "") if isinstance(error, dict) else str(error)
        return Reply(response.status_code, data, code)

    def get(self, path, params=None, polling=False, tries=5, budget=20):
        """Reads are always safe to repeat."""
        deadline = self.clock.now().timestamp() + (120 if polling else budget)
        reply = Reply(None, {}, "not sent")
        for attempt in range(tries):
            reply = self.send_once("GET", path, deadline, params=params, polling=polling)
            if reply.status == 200:
                return reply.body
            if reply.status and 400 <= reply.status < 500 and reply.status != 429:
                break
            if self.clock.now().timestamp() >= deadline:
                break
            if attempt < tries - 1 and reply.status != 429:
                self.clock.sleep(backoff_seconds(attempt))
        raise TmsError(reply.status, reply.error)

    def get_shipment(self, awb, **options):
        return self.get(f"/v1/shipments/{awb}", **options)

    def get_pincode(self, pincode):
        return self.get(f"/v1/pincodes/{pincode}")

    def find_ndr(self, awb):
        rows = rows_in(self.get("/v1/ndr", {"awb": awb}))
        return next((row for row in rows if row.get("awb") == awb), None)

    def all_ndrs(self, status="open"):
        """Every NDR on every page. Raises if a page keeps failing, so none is skipped silently."""
        page = 1
        while page:
            body = self.get("/v1/ndr", {"status": status, "page": page, "per_page": 50}, polling=True)
            yield from rows_in(body)
            page = find_field(body, "next_page")
            if page is NOT_THERE:  # never treat an unknown format as "that was the last page"
                raise TmsError(200, "no next_page in the answer")


NOT_THERE = object()


def find_field(body, name):
    """The value of a field at any depth. The docs do not say how answers are nested."""
    if isinstance(body, dict):
        if name in body:
            return body[name]
        body = list(body.values())
    if isinstance(body, list):
        for value in body:
            found = find_field(value, name)
            if found is not NOT_THERE:
                return found
    return NOT_THERE


def rows_in(body):
    """Every NDR record in an answer, whatever the lists around them are called."""
    if isinstance(body, dict):
        if "ndr_id" in body and "awb" in body:
            return [body]
        body = list(body.values())
    if isinstance(body, list):
        return [row for value in body for row in rows_in(value)]
    return []
