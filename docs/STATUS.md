# Status

| Phase | State | Time |
|---|---|---|
| 0 Deployment base | done, live check passed 2026-12-26 14:05 IST | about 1 h 35 min of clock time, mostly account setup (plan: 15 min) |
| 1 Probe the TMS | blocked: no sandbox key | in progress |
| 2 TMS client and safe writes | not started | |
| 3 Agent and test hooks | not started | |
| 4 Messy cases and LLM fallback | not started | |
| 5 Ops console and customer chat | not started | |
| 6 Poller, webhook, reminder | not started | |
| 7 Documents and release | not started | |

Started: 2026-12-26 about 12:30 IST. Budget: 5 hours.

## Decisions
- Hosting: Render free web service with no disk, plus an external free Postgres.
  This replaces the paid service with a 1 GB disk and SQLite in the first plan.
  SQLite is for local work only.
- On every startup, even with POLLER_ENABLED=false, the app must resume pending TMS
  writes and handle overdue reminders. To build in Phases 2 and 6.
- Postgres host: Neon, Singapore, branch production. Render's DATABASE_URL takes the
  direct (unpooled) string, because one worker keeps its own small pool.
- neon.ts writes live credentials to .env.neon (git-ignored). The app does not read that
  file, so local runs and tests stay on SQLite.
- The database connection and the "db" field in /healthz came early, from Phase 2.
- Phase 2 live check: a row must survive a Render restart, in Postgres.
- Plain settings are changed in render.yaml, not in the dashboard, because a
  Blueprint sync can overwrite dashboard values.

## Broken or at risk
- Blocker: POST /v1/sandbox/tenants returned 500 INTERNAL on every try on 2026-12-26
  (over 30 tries in about 30 minutes, with different names). No TMS key yet.
- The free service sleeps after 15 idle minutes and takes about a minute to wake.
  The first test-hook call after a quiet period may time out.

- Neon's free plan has a monthly compute limit. Keeping the site awake all day also
  keeps the database awake, and could use the limit up.

## Next
- Get a TMS key (sandbox recovers, or one from the assignment owner), then probe.
