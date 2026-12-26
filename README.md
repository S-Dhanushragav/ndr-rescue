# Dellivery NDR Rescue

Work in progress. Run locally:

    python -m venv .venv
    pip install -r requirements.txt
    uvicorn app.main:app --reload

Then open http://localhost:8000/healthz

Run the tests with `python -m pytest`.

## Hosting and its limits

The live app runs on Render's free web service (Singapore), described in
`render.yaml`. Data is stored in an external free Neon Postgres database. Local work uses
SQLite.

- **It sleeps.** Render stops a free service after 15 minutes without visitors, and
  the next request takes about a minute to wake it.
- **Nothing runs while it sleeps.** Polling, reminders and retries stop, so on this
  plan we cannot promise to contact every customer within 30 minutes.
- **Planned, not built yet:** on startup the app will resume pending TMS writes and
  overdue reminders, so they are late but not lost.
- **For a real pilot:** use a paid, always-on service. The app design stays the same.

## AI usage log

| Phase | Tool | What it did |
|---|---|---|
| 0 | Claude Code | Render Blueprint, commit and database check in `/healthz`, Neon Postgres setup, tests, hosting notes |
