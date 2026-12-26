# Status

Last update: 26 December 2026.

| Phase | State |
|---|---|
| 0 Deployment base | Done, live check passed |
| 1 Probe the TMS | **Blocked.** The sandbox does not create keys, so `docs/tms_findings.md` does not exist |
| 2 TMS client and safe writes | Built, live, tests pass. Missing: one real re-attempt |
| 3 Agent and test hooks | Built, deployed. Missing: `scripts/live_check.py` against the real TMS |
| 4 Messy cases and LLM fallback | Built, deployed. Missing: a real LLM call, live check with a key |
| 5 Console and customer chat | Built, deployed. Demo mode is on. The owner still has to check the login |
| 6 Poller, webhook, reminder | Built, deployed, runs on the simulated TMS only. Missing: a TMS key |
| 7 Documents and release | Written. The final live check is missing |

## Next
1. `TMS_API_KEY` on Render. This switches demo mode off and starts polling.
2. Register the webhook with the TMS, and see one new NDR arrive without a manual step.
3. Check on the live site that exactly one reminder is sent.
4. Optional: `LLM_API_KEY` on Render, then one real call.

The TMS returned 500 for every new key on 26 December until about 17:05 IST. The formats we had
guessed are now checked, see `docs/tms_findings.md`. Still a guess: the body of a webhook event.

## Decisions
- Plain settings are changed in `render.yaml`, not in the dashboard, because a Blueprint sync
  can overwrite dashboard values. Secrets are only in the dashboard.
- `neon.ts` writes live credentials to `.env.neon` (git-ignored). The app does not read that file.
- An outside pinger calls `/ping`, which does not use the database. Render's health check uses it
  too: `/healthz` queries the database, and Render calls the check every few seconds, so Neon
  could never sleep. The worker also slows to one pass every 30 minutes when the site is quiet.
- `create_all` only adds missing tables. A changed column needs a manual change in Neon.
