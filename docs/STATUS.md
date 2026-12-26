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

## Blockers
1. **TMS key.** `POST /v1/sandbox/tenants` returned `500 INTERNAL` on every try on 26 December
   (about 60). Invalid JSON gets a proper 400, so the fault is inside the TMS.

## When we have a key
1. Put it in `.env` and on Render as `TMS_API_KEY`. This also switches demo mode off.
2. Probe the sandbox, write `docs/tms_findings.md`, fix the guesses below.
3. Run `python scripts/live_check.py`.
4. Set `POLLER_ENABLED` to `"true"` in `render.yaml`, register the webhook, check one reminder.

## Guesses to check against the real TMS
- `tms_client.all_ndrs`: `next_page` is a page number. It is found at any depth in the answer.
- `writes.seen_in_timeline`: timeline entries contain the date and slot, or line1 and
  pincode, exactly as we sent them. A wrong guess leaves a write uncertain, not lost.
- `agent.is_serviceable`: the pincode answer has a field whose name contains "servic".
- `console.full_ndr`: the sandbox and webhook answers contain an NDR or at least its AWB.
- `fake_tms`: reply formats and error codes for shipments, pincodes and writes.

## Decisions
- Plain settings are changed in `render.yaml`, not in the dashboard, because a Blueprint sync
  can overwrite dashboard values. Secrets are only in the dashboard.
- `neon.ts` writes live credentials to `.env.neon` (git-ignored). The app does not read that file.
- An outside pinger calls `/ping`, which does not use the database. Render's health check uses it
  too: `/healthz` queries the database, and Render calls the check every few seconds, so Neon
  could never sleep. The worker also slows to one pass every 30 minutes when the site is quiet.
- `create_all` only adds missing tables. A changed column needs a manual change in Neon.
