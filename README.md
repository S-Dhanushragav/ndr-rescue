# Dellivery NDR Rescue

Work in progress. Run locally:

    python -m venv .venv
    pip install -r requirements.txt
    uvicorn app.main:app --reload

Then open http://localhost:8000/healthz

Run the tests with `python -m pytest`. They use SQLite. To run them on a local
Postgres, set `TEST_DATABASE_URL` (every table in it is emptied).

## Hosting and its limits

The live app runs on Render's free web service (Singapore), described in
`render.yaml`. Data is stored in an external free Neon Postgres database. Local work uses
SQLite.

- **It sleeps.** Render stops a free service after 15 minutes without visitors, and
  the next request takes about a minute to wake it.
- **Nothing runs while it sleeps.** Polling, reminders and retries stop, so on this
  plan we cannot promise to contact every customer within 30 minutes.
- **Unfinished TMS writes are resumed on startup** with their original key, so they
  are late but not lost. Overdue reminders are planned, not built yet.
- **For a real pilot:** use a paid, always-on service. The app design stays the same.

## AI usage log

| Phase | Tool | What it did |
|---|---|---|
| 0 | Claude Code | Render Blueprint, commit and database check in `/healthz`, Neon Postgres setup, tests, hosting notes |
| 2 | Claude Code | Tables, TMS client, safe write queue, fake TMS, fault tests |
| 3 | Claude Code | Language rules, replies in 4 languages, conversation flow, test hooks, eval script |
| 4 | Claude Code | 50 messy conversations, PII masking, optional LLM fallback |
| 5 | Claude Code | Ops console, customer chat, login, metrics |
| 6 | Claude Code | Poller, webhook, one reminder, catch-up at startup |
