# TMS findings

Probed on the real sandbox on 26 Dec 2026. Facts only.
The sandbox moved to a new address that evening (`TMS_BASE_URL`). Old keys do not work there. The docs page
is identical, and `scripts/live_check.py` was run again on the new address.

## Reading
- `GET /v1/ndr` -> `{"data": [...], "page", "per_page", "total", "next_page"}`. A new key has 2,000
  open NDRs. `next_page` is a number, or null at the end. With `?awb=` the row also has `status`.
- `GET /v1/shipments/{awb}` -> `awb, brand, status, payment_mode, cod_amount, address,
  next_attempt, opted_out, timeline`. Unknown AWB: 404 `NOT_FOUND`.
- `GET /v1/pincodes/{pincode}` -> `{"pincode", "valid", "serviceable"}`. It gives no city.
  5 digits: 200 with `valid: false`. 600001 and 999999: `serviceable: false`.
- Random `500 INTERNAL "Upstream timeout"` happens on reads. A retry worked.

## Writes
A success is 200 with `awb, status, next_attempt, address, payment_mode, payment_link, opted_out`.

| Write | New state | Timeline event and detail |
|---|---|---|
| reattempt | `REATTEMPT_SCHEDULED`, NDR closed | `REATTEMPT_SCHEDULED`, `2026-12-28 evening: note` |
| address | still `NDR` | `ADDRESS_UPDATED`, `line1, pincode` |
| payment-mode | still `NDR`, `PREPAID_PENDING` | `PAYMENT_LINK_SENT`, the link |
| rto | `RTO_CONFIRMED` | `RTO_CONFIRMED`, the reason |
| opt-out | still `NDR`, `opted_out: true` | `CUSTOMER_OPTED_OUT`, empty |

So a re-attempt is still needed after an address or prepaid change.

Errors are `{"error": {"code", "message"}}`: 422 `SUNDAY`, `BAD_DATE`, `BAD_SLOT`, `BAD_PINCODE`,
`NOT_SERVICEABLE`, and 409 `OPTED_OUT` for a re-attempt after opt-out.

## Idempotency
- Same key again: the first answer, with header `Idempotent-Replay: true`, and no second entry.
- Same key with a different body: also the first answer. The new body is silently ignored, so our
  key must include the payload.
- A second re-attempt with a new key is accepted and adds a second entry. A re-attempt after RTO
  is accepted too. The TMS does not protect against this. Our code has to.

## Surprises
- Every NDR from `POST /v1/sandbox/ndr` copies the first seeded customer, with the same phone
  number. A STOP blocked by phone would silence every later test NDR of that key. These AWBs start
  with `DLVS`, so for them STOP covers one shipment. Seeded customers all have different phones.
- `POST /v1/sandbox/tenants` returned 500 for hours on 26 Dec, and worked from about 17:05 IST.
