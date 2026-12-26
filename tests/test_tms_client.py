import pytest

from app import models
from app.tms_client import CUSTOMER_LIMIT, POLLING_LIMIT, TmsError


def test_429_waits_for_retry_after(tms):
    tms.add_ndr()
    tms.fail("/v1/shipments", "429", 7)
    tms.client().get_shipment("AWB-key-a-1")
    first, second = [request[0] for request in tms.requests]
    assert second - first >= 7


def test_two_keys_do_not_share_a_limit(tms):
    tms.add_ndr("key-a")
    tms.add_ndr("key-b")
    start = tms.clock.now()
    for _ in range(CUSTOMER_LIMIT):
        tms.client("key-a").get_shipment("AWB-key-a-1")
    tms.client("key-b").get_shipment("AWB-key-b-1")
    assert tms.clock.now() == start  # nobody waited
    tms.client("key-a").get_shipment("AWB-key-a-1", budget=90)
    assert (tms.clock.now() - start).total_seconds() >= 60


def test_never_more_than_the_limit_in_any_minute(tms):
    tms.add_ndr()
    for _ in range(100):
        tms.client().get_shipment("AWB-key-a-1", budget=90)
    times = [request[0] for request in tms.requests]
    assert all(times[i + CUSTOMER_LIMIT] - times[i] >= 60 for i in range(len(times) - CUSTOMER_LIMIT))


def test_polling_leaves_room_for_customers(tms):
    tms.add_ndr()
    start = tms.clock.now()
    for _ in range(POLLING_LIMIT):
        tms.client().get("/v1/ndr", polling=True)
    tms.client().get_shipment("AWB-key-a-1")
    assert tms.clock.now() == start


def test_pagination_reads_every_page_even_when_one_fails(tms):
    for _ in range(120):
        tms.add_ndr()
    tms.fail("page=2", "500_before")
    rows = list(tms.client().all_ndrs())
    assert len({row["awb"] for row in rows}) == len(rows) == 120


def test_a_page_that_keeps_failing_is_an_error_not_a_gap(tms):
    for _ in range(120):
        tms.add_ndr()
    tms.fail("page=2", "500_before", times=5)
    with pytest.raises(TmsError):
        list(tms.client().all_ndrs())


def test_stored_key_is_encrypted_and_reused():
    tenant = models.save_tenant("secret-tms-key", is_eval=True)
    assert "secret-tms-key" not in tenant.key_encrypted + tenant.key_hash
    assert models.decrypt(tenant.key_encrypted) == "secret-tms-key"
    assert models.save_tenant("secret-tms-key").id == tenant.id
