# Dellivery NDR Rescue

When a delivery fails (an NDR), this agent messages the customer in English, Hindi,
Hinglish or Tamil, fixes the problem, and writes the result to the transport system (TMS).
The ops team sees every conversation and can take over at any time.

- **Live site:** https://ndr-rescue-8h9t.onrender.com/login (see "Hosting" if it is slow)
- **Test login:** user `ops`. The password is shared with the submission, not in this repo.
- **More:** [ARCHITECTURE.md](ARCHITECTURE.md), [docs/discovery.md](docs/discovery.md), [docs/STATUS.md](docs/STATUS.md)

## Try it in 2 minutes

1. Log in on the live site and click **Create test NDR**. This makes a new delivery in the TMS sandbox.
2. Open the **customer chat** link and send `day after tomorrow evening`, then `yes`. If the agent
   offers another day (no Sundays), `yes` accepts it.
3. Go back to the conversation page to see the TMS write and the full timeline.
4. On another test NDR, click **Take over** and write as the customer. The agent stays silent until
   you click **Release to agent**.
5. Send `STOP`, then anything else. You get one goodbye message, then nothing.
6. Open **Daily report** for rescues, cost per rescue and the CSV.

The same agent through the test hooks, with your own TMS key:

    curl -X POST https://ndr-rescue-8h9t.onrender.com/api/eval/conversations \
      -H "Content-Type: application/json" -d '{"awb": "<awb>", "tms_api_key": "<key>"}'
    curl -X POST https://ndr-rescue-8h9t.onrender.com/api/eval/conversations/<conversation_id>/messages \
      -H "Content-Type: application/json" -d '{"text": "kal shaam ko bhej do"}'

## Feature status

"Tested" means automated tests against a fake TMS. "Live" means it was also checked on the live
site with the real TMS sandbox on 26 December 2026, mostly by `scripts/live_check.py`. What the real TMS does is in
[docs/tms_findings.md](docs/tms_findings.md).

| Feature | State |
|---|---|
| Demo mode: the console and chat use a simulated TMS while there is no key | Built and tested. Every console page says so |
| Test hooks `/api/eval/...` | Built, tested, live |
| Re-attempt, address, prepaid, return, STOP | Built, tested, live |
| Safe writes: no double booking after a lost answer or a restart | Built and tested on SQLite and Postgres |
| Four languages, with date, slot and address rules | Built, tested, live (at least one case in each) |
| Ops console, takeover, metrics | Built, tested, live. Finishing a case by hand is tested only |
| **Bonus: daily report for Ritu**, with cost per rescue against her ₹10 limit, and CSV | Built, tested, live |
| Customer chat page (a web page, not real WhatsApp) | Built, tested, live |
| Poller, webhook, one reminder, hand-over to ops | Built, tested, live. Hand-over after silence is tested only |
| LLM fallback (Gemini) | Built and tested with a fake LLM. Never called for real yet |

## Tests done

Last full run: 26 December 2026, about 18:00 IST.

| Test | Result |
|---|---|
| Automated tests on SQLite, Python 3.12 | 181 passed |
| The same tests on Postgres 17 | 180 passed, 1 skipped (it is only for SQLite) |
| 300 sample conversations, played on Saturday 26 and on Tuesday 29 December | 300/300 on both dates |
| 8 conversations on the live site, checked in the real TMS | 8/8 |

**Live conversations** (`python scripts/live_check.py`). Each one makes a new sandbox NDR, talks to the
test hooks, then reads the shipment from the TMS. Polling was running at the same time.

| Case | Checked in the TMS |
|---|---|
| Re-attempt in English | Booked for Monday evening, because tomorrow is a Sunday |
| "kal shaam ko bhej do" in Hinglish | Booked for Monday evening |
| Hindi address with a 5-digit pincode | Asked again, then the address was updated |
| Prepaid in Tamil | Payment mode changed |
| "I never ordered this" | Asked once, then returned |
| STOP, then another message | Opted out, then silence |
| Abuse | One polite reply, no write |
| "Give me 20% off" | Refused politely, no write |

The slowest answer in the last run took 4.3 seconds. Most took under 2.

**Also checked live**

| Check | Result |
|---|---|
| New NDRs arrive without a manual step | 3 of 3, within about 10 seconds, by webhook |
| Reminder, with a short waiting time | Exactly one for each of 14 waiting chats |
| Login, daily report, CSV, test NDR, customer chat without login | Work. Pages redirect to the login when logged out |
| Human takeover | Agent silent, then answers again after release |

**Faults tested with the fake TMS** (`tests/test_writes.py`, `tests/test_tms_client.py`): answer lost after
booking, 500 before and after the write, 429 with Retry-After, a restart between saving and sending,
two confirmations at the same time, and a failing page while reading NDRs. None of them books twice.

**Not tested for real:** a real LLM call, real WhatsApp, the hand-over after two silent waiting times on
the live site, and many customers at once.

Read the 300/300 with care: the samples contain only 129 different opening messages, and the rules
were written after reading them. `tests/test_messy.py` has more conversations worded differently, and
all pass, but the same author wrote them. Real customers will find gaps. When the rules cannot
understand a message, the agent asks again, then hands over to ops.

## Run it locally

Python 3.12.

    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt        (Linux or Mac: .venv/bin/pip)
    copy .env.example .env                               (then fill it in)
    .venv\Scripts\python -m uvicorn app.main:app --reload

Open http://localhost:8000. Tests: `python -m pytest`. They use SQLite and a fake TMS. To run
them on a local Postgres, set `TEST_DATABASE_URL` (every table in it is emptied).
With a TMS key, `python scripts/live_check.py` tests the live site against the real sandbox.

## Where to look in the code

| File | Job |
|---|---|
| `app/understand.py` | Turns a message into facts: intent, day, slot, address. It never decides |
| `app/agent.py` | Picks the next step from those facts |
| `app/writes.py` | The only code that writes to the TMS. Saves first, then sends with the same key |
| `app/tms_client.py` | Rate limit, retries and pagination |
| `app/worker.py` | Polling, the one reminder, and unfinished writes |
| `app/console.py`, `app/report.py` | Ops console, customer chat, metrics and daily report |
| `tests/fake_tms.py` | A fake TMS that can lose answers, fail and rate-limit |

## Settings

| Name | Meaning |
|---|---|
| `TMS_BASE_URL`, `TMS_API_KEY` | The TMS and our own key. The test hooks use the key in each request instead |
| `DATABASE_URL` | SQLite locally, Postgres on Render |
| `SECRET_KEY` | Long random text. Encrypts stored TMS keys and signs the login. If it changes, stored keys cannot be read |
| `CONSOLE_USER`, `CONSOLE_PASSWORD` | Ops login. With no password, nobody can log in |
| `EVAL_HOOKS_ENABLED` | `true` switches the two test hooks on |
| `DEMO_MODE` | `true` uses the simulated TMS while `TMS_API_KEY` is empty. The test hooks never use it |
| `LLM_API_KEY`, `LLM_MODEL` | Optional Gemini fallback. Everything works without it |
| `POLLER_ENABLED`, `POLL_INTERVAL_SECONDS` | Background reading of new NDRs |
| `AUTO_CONTACT_LIMIT` | Most conversations started in one polling round |
| `REMINDER_AFTER_SECONDS`, `HANDOFF_AFTER_SECONDS` | Silence before the one reminder, then before ops |
| `WEBHOOK_SECRET` | Last part of the webhook address: `/webhooks/tms/<secret>` |
| `LIVE_URL` | Only for `scripts/live_check.py` |

`/healthz` shows the live commit, whether the database answers, and the names (never the
values) of settings that are missing.

## Hosting and its limits

The live app runs on Render's free web service (Singapore), described in `render.yaml`.
Data is in an external free Neon Postgres database.

- **It can sleep.** Render stops a free service after 15 minutes without visitors, and says waking
  takes about a minute. An outside pinger should call `/ping` every 5 minutes to prevent this.
- **It can still go down.** Render may restart a free service at any time. On 26 Dec the site
  did not answer for at least 6 minutes. We did not find the cause for certain.
- **The database rests too.** Neon's free plan has a monthly compute limit. So `/ping` does not use
  the database, and when nobody uses the site the worker checks it only every 30 minutes.
- **Background work can be late.** When the site is quiet, polling, reminders and retries can wait
  up to 30 minutes, or longer after a restart. So on this plan we cannot promise the 30-minute
  first contact that the client asked for.
- **Nothing is lost.** On startup the app resumes unfinished TMS writes with their original
  keys and handles overdue reminders. They are late, not lost.
- **For a real pilot,** use a paid, always-on service. The code stays the same.

## What I would do next

- Connect real WhatsApp. The customer chat is only a web page.
- Run a pilot with one brand on always-on hosting, and measure how many rescued parcels are delivered.
- Limit wrong passwords and give each ops person their own login.
- Add a rule for how long personal data is kept.

More limits are listed in [ARCHITECTURE.md](ARCHITECTURE.md).

## AI usage log

I directed this project: the scope, the safety and conversation rules in `CLAUDE.md`, the phase plan,
and choices such as the hosting and the bonus report. I used Claude Code as my coding assistant to
turn that plan into code faster, test it, and improve it.

| Phase | Tool | What it did |
|---|---|---|
| 0 | Claude Code | Render Blueprint, commit and database check in `/healthz`, Neon Postgres setup, tests, hosting notes |
| 1 | Claude Code | Probed the real TMS and wrote `docs/tms_findings.md`. Done last, because the sandbox gave no keys until the evening of 26 December |
| 2 | Claude Code | Tables, TMS client, safe write queue, fake TMS, fault tests |
| 3 | Claude Code | Language rules, replies in 4 languages, conversation flow, test hooks, eval script |
| 4 | Claude Code | 50 messy conversations, PII masking, optional LLM fallback |
| 5 | Claude Code | Ops console, customer chat, login, metrics |
| 6 | Claude Code | Poller, webhook, one reminder, catch-up at startup |
| 7 | Claude Code | These documents, the secret scan, and demo mode |
| Bonus | Claude Code | Daily report page and CSV |
| Hosting | Claude Code | `/ping` for the pinger, and a worker that rests when the site is quiet |
| Live checks | Claude Code | Found and fixed two problems: STOP on one test NDR silenced the others, and "20% off" was not understood |

At run time, the only AI is the optional Gemini fallback. It sees masked text and picks from a
fixed list. It never writes to a customer.
