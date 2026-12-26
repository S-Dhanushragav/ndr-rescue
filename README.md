# Dellivery NDR Rescue

When a delivery fails (an NDR), this agent messages the customer in English, Hindi,
Hinglish or Tamil, fixes the problem, and writes the result to the transport system (TMS).
The ops team sees every conversation and can take over at any time.

- **Live site:** https://ndr-rescue-8h9t.onrender.com (see "Hosting" if it is slow)
- **Test login:** user `ops`. The password is shared with the submission, not in this repo.
- **More:** [ARCHITECTURE.md](ARCHITECTURE.md), [docs/discovery.md](docs/discovery.md), [docs/STATUS.md](docs/STATUS.md)

## Feature status

"Tested" means automated tests against a fake TMS. "Live" means `scripts/live_check.py` also passed
on the live site with the real TMS sandbox, on 26 December 2026. What the real TMS does is in
[docs/tms_findings.md](docs/tms_findings.md).

| Feature | State |
|---|---|
| Demo mode: the console and chat use a simulated TMS while there is no key | Built and tested. Every console page says so |
| Test hooks `/api/eval/...` | Built, tested, live |
| Re-attempt, address, prepaid, return, STOP | Built, tested, live |
| Safe writes: no double booking after a lost answer or a restart | Built and tested on SQLite and Postgres |
| Four languages, with date, slot and address rules | Built and tested |
| Ops console, takeover, finish by hand, metrics | Built and tested |
| **Bonus: daily report for Ritu**, with cost per rescue against her ₹10 limit, and CSV | Built and tested |
| Customer chat page (a web page, not real WhatsApp) | Built and tested |
| Poller, webhook, one reminder, hand-over to ops | Built and tested. Not yet proven on the live site with the real TMS |
| LLM fallback (Gemini) | Built and tested with a fake LLM. Never called for real yet |

## Evaluation

`python scripts/run_eval.py --today 2026-12-29` plays the 300 sample conversations and
checks what was written to the fake TMS, not only what was understood.

| Date used | Score |
|---|---|
| Tuesday 29 December 2026 | 300/300 |
| Saturday 26 December 2026 (tomorrow is a Sunday) | 300/300 |

Read this with care: the samples contain only 129 different opening messages, and the rules
were written after reading them. `tests/test_messy.py` has 50 conversations worded
differently, and all pass, but the same author wrote them. Real customers will find gaps.
When the rules cannot understand a message, the agent asks again, then hands over to ops.

## Run it locally

Python 3.12.

    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt        (Linux or Mac: .venv/bin/pip)
    copy .env.example .env                               (then fill it in)
    .venv\Scripts\python -m uvicorn app.main:app --reload

Open http://localhost:8000. Tests: `python -m pytest`. They use SQLite and a fake TMS. To run
them on a local Postgres, set `TEST_DATABASE_URL` (every table in it is emptied).
With a TMS key, `python scripts/live_check.py` tests the live site against the real sandbox.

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

## AI usage log

I used Claude Code to write most of this code from my rules in `CLAUDE.md` and my phase plan.

| Phase | Tool | What it did |
|---|---|---|
| 0 | Claude Code | Render Blueprint, commit and database check in `/healthz`, Neon Postgres setup, tests, hosting notes |
| 1 | Claude Code | Tried to probe the TMS. Blocked: the sandbox would not create a key |
| 2 | Claude Code | Tables, TMS client, safe write queue, fake TMS, fault tests |
| 3 | Claude Code | Language rules, replies in 4 languages, conversation flow, test hooks, eval script |
| 4 | Claude Code | 50 messy conversations, PII masking, optional LLM fallback |
| 5 | Claude Code | Ops console, customer chat, login, metrics |
| 6 | Claude Code | Poller, webhook, one reminder, catch-up at startup |
| 7 | Claude Code | These documents, the secret scan, and demo mode |
| Bonus | Claude Code | Daily report page and CSV |
| Hosting | Claude Code | `/ping` for the pinger, and a worker that rests when the site is quiet |

At run time, the only AI is the optional Gemini fallback. It sees masked text and picks from a
fixed list. It never writes to a customer.
