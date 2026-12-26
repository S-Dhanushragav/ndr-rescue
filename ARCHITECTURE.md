# Architecture

One Python process: FastAPI, one background thread, and one database.

```mermaid
flowchart LR
    C[Customer chat page] --> A
    T[Test hooks] --> A
    O[Ops console] --> A
    A[agent.py<br>decides the next step] --> U[understand.py<br>local rules give facts]
    A -. only if the rules fail .-> M[masking.py] -.-> L[llm.py<br>Gemini, fixed answers]
    A --> R[replies.py<br>all customer text]
    A --> W[writes.py<br>save first, then send]
    K[worker.py<br>poll, remind, retry] --> A
    K --> W
    H[TMS webhook] --> A
    W --> Q[tms_client.py<br>rate limit and retries]
    K --> Q
    Q --> TMS[(TMS)]
    A --> D[(Postgres or SQLite)]
    W --> D
```

## One message, step by step
1. The message is saved. If the customer opted out, or ops has taken over, the agent stays
   silent. STOP still works during a takeover.
2. `understand.py` turns the text into facts: intent, day, slot, address, language.
3. `agent.py` picks the next step from those facts and the conversation state.
4. Before any write, the agent repeats the details and waits for a clear yes. "Yes but
   evening" is a change, not a yes. STOP is the only write without a yes.
5. The answer comes from a fixed template in `replies.py`.

## Data model

| Table | One row is | Important rule in the database |
|---|---|---|
| `tenants` | one TMS key, encrypted | the hash of a key is unique |
| `ndrs` | one failed delivery | unique per tenant |
| `conversations` | one chat, with state and collected details | one open conversation per NDR |
| `messages` | one message | |
| `tms_writes` | one intended TMS write | unique idempotency key; **one active re-attempt per NDR** |
| `events` | one step on the timeline | |
| `opt_outs` | one phone hash that said STOP | unique per tenant and phone |

Opt-outs are per tenant because every sandbox key gets the same 2,000 customers. Without
this, one tester's STOP would silence another tester's conversation.
Test NDRs made with `POST /v1/sandbox/ndr` (AWB `DLVS...`) all share one phone number, so for them
a STOP covers one shipment only.

## What happens when the TMS answer is lost

```mermaid
sequenceDiagram
    participant A as agent
    participant W as writes.py
    participant D as database
    participant T as TMS
    A->>W: customer said yes
    W->>D: save the write and its key
    W->>T: POST with the key
    T--xW: booked, but the answer is lost
    W->>T: same body, same key
    T-->>W: 200, no second booking
    W->>D: confirmed
    W-->>A: booked
```

- The key is a hash of tenant, NDR, action and body, so the same request always has the same key.
- If all tries fail, we read the shipment and look for our write in its timeline.
- If that does not settle it, the write is **uncertain**: the customer hears "noted, our team
  will confirm", ops sees it, and the worker retries with the same key.
- An uncertain re-attempt blocks a different day or slot. Ops decides, so nothing is booked twice.
- After a restart, unfinished writes continue with their saved keys.

This relies on the TMS removing duplicates by key. We checked this on the sandbox. A second
re-attempt with a new key is accepted, so only our own rules prevent a double booking.

## Trade-offs

| Choice | Why | Cost |
|---|---|---|
| Free hosting, kept awake by a pinger | No cost for a pilot demo | It can still restart. When the site is quiet, background work runs only every 30 minutes, to save database hours |
| Postgres live, SQLite local | Render's free plan has no disk; SQLite needs no setup | Rules must work on both, so tests run on both |
| One process, one worker | Locks and the rate limit can live in memory | It cannot scale out. The database rules still prevent double booking |
| Rules before the LLM | Fast, free, testable, and private | New wording can be missed; then we ask again |
| Templates, not generated text | Nobody can be promised a discount | Replies sound less personal |
| Personal data is stored in our database | Ops needs the chat and address | It needs a retention rule before a real pilot |

## Known limits
- Demo mode (`demo_tms.py`) keeps its simulated TMS in memory, so a restart empties it. Our own
  records stay in the database. The test hooks never use it.
- Masking hides emails, phone numbers, long numbers, and the name and address we know. It
  cannot hide another person's name that the customer types.
- Tables are created at startup. There is no migration tool, so a changed column is a manual step.
- The login has one shared user and no limit on wrong passwords.
