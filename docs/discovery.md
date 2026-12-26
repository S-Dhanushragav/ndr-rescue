# Discovery: NDR rescue pilot for Dellivery

Sources: the client brief, the kick-off call, and the 2,000 sample NDRs in the pilot pack.

## The problem
About 18% of cash-on-delivery shipments fail on the first attempt. A 40-person desk calls
customers from a spreadsheet and reaches about 35% of them, usually after the courier has
already marked the parcel for return. Each return costs the brand INR 150 to 200, and brands
are leaving because of it.

## Users

| Who | What they need |
|---|---|
| Customer | Fix the delivery in their own language, in a few messages, and be left alone if they ask |
| Fatima's NDR desk | See every conversation, know which need a person, take over |
| Ritu, Head of Last-Mile Operations | How many were rescued, and the cost of each. Above INR 10 she needs a story for finance |
| Karan, TMS engineer | No double bookings, and no flood of requests |
| Brands | Fewer returns, and nobody promising discounts in their name |

## Today and with the agent

| Step | Today | With the agent |
|---|---|---|
| First contact | A call, often too late | A chat message, target within 30 minutes |
| Language | Depends on who calls | English, Hindi, Hinglish or Tamil |
| Fix | Typed in by hand | Written to the TMS after the customer says yes |
| No answer | More calls | One reminder, then the desk |

## Success after 4 weeks

| Measure | Baseline | Target |
|---|---|---|
| Return rate on pilot brands | 31% | below 24% |
| Customers reached | about 35% | to agree with Ritu |
| Re-attempt success | not given | above 70% |
| Median time to resolve | not given | under 2 hours |
| Cost per rescue | not given | below INR 10 |

The console and the daily report show contacted, rescued, time to resolve and estimated cost. They cannot
show the return rate or re-attempt success: those need the final delivery result.
**In week 1, first measure the missing baselines.**

## What the sample data says
- 757 of 2,000 failures (38%) are "not reachable" and 462 (23%) are address problems. Together
  they are 61%, so the slot and address flows matter most.
- 613 customers (31%) have no language on file, so the first message is in two languages.
- 1,015 (51%) are already on attempt 2, so speed matters.

## In scope
A new slot, a corrected address, online payment instead of cash, return, STOP, takeover by
the desk, one reminder, and the console.

## Out of scope
- Real WhatsApp or SMS. The pilot uses a web chat page.
- Refunds, discounts, or creating payment links.
- Voice messages, photos, and other languages.
- Changing a re-attempt that is already booked. The desk does that.

## Risks

| Risk | What we do |
|---|---|
| Double booking | One saved key per write, and a database rule: one re-attempt per NDR |
| Messaging someone after STOP | Blocked by phone number, for the agent and for ops |
| Personal data in AI logs | Rules first, masked text only, addresses never sent |
| A promise the brand must pay for | Fixed templates only |
| The TMS is slow or down | Retry safely. If unsure, tell the customer we noted it and tell the desk |
| Free hosting sleeps | Work resumes on startup. A real pilot needs a paid service |
| The desk gets too many hand-overs | Watch the reasons weekly and improve the most common one |

## Open questions
1. Does the TMS always remove duplicates by Idempotency-Key, and for how long?
2. After an address or prepaid change, does the courier still need a re-attempt?
3. Which chat channel will the pilot use, and who has customer consent for it?
4. During which hours may we message customers?
5. Does STOP apply to one brand or to all Dellivery shipments?
6. How long may we keep chats and addresses?
7. When exactly does each slot start and end? We assume they end at 12:00, 16:00 and 20:00.
8. What does the desk cost per rescue today?
