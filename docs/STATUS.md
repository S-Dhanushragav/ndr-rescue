# Status

Last update: 26 December 2026.

| Phase | State |
|---|---|
| 0 Deployment base | Done, live check passed |
| 1 Probe the TMS | **Blocked.** The sandbox does not create keys, so `docs/tms_findings.md` does not exist |
| 2 TMS client and safe writes | Built, live, tests pass. Missing: one real re-attempt |
| 3 Agent and test hooks | Built, deployed. Missing: `scripts/live_check.py` against the real TMS |
| 4 Messy cases and LLM fallback | Built, deployed. Missing: a real LLM call, live check with a key |
| 5 Console and customer chat | Built, deployed. Missing: live login check, needs the Render settings below |
| 6 Poller, webhook, reminder | Built, deployed, switched off. Missing: a TMS key |
| 7 Documents and release | Written. The final live check is missing |

## Blockers
1. **TMS key.** `POST /v1/sandbox/tenants` returned `500 INTERNAL` on every try on 26 December
   (about 60). Invalid JSON gets a proper 400, so the fault is inside the TMS.
2. **Render settings.** `/healthz` lists `SECRET_KEY`, `CONSOLE_PASSWORD` and `WEBHOOK_SECRET` as
   missing. Without `SECRET_KEY` the test hooks answer 500 and nobody can log in.

## When we have a key
1. Put it in `.env` and on Render as `TMS_API_KEY`.
2. Probe the sandbox, write `docs/tms_findings.md`, fix the guesses below.
3. Run `python scripts/live_check.py`.
4. Set `POLLER_ENABLED` to `"true"` in `render.yaml`, register the webhook, check one reminder.

## Guesses to check against the real TMS
- `tms_client.rows_in`: an NDR page holds one list; `next_page` is a page number.
- `writes.seen_in_timeline`: timeline entries contain the date and slot, or line1 and
  pincode, exactly as we sent them. A wrong guess leaves a write uncertain, not lost.
- `agent.is_serviceable`: the pincode answer has a field whose name contains "servic".
- `console.full_ndr`: the sandbox and webhook answers contain an NDR or at least its AWB.
- `fake_tms`: reply formats and error codes for shipments, pincodes and writes.

## Decisions
- Plain settings are changed in `render.yaml`, not in the dashboard, because a Blueprint sync
  can overwrite dashboard values. Secrets are only in the dashboard.
- `neon.ts` writes live credentials to `.env.neon` (git-ignored). The app does not read that file.
- Keeping the free site awake all day would also keep Neon awake and could use up its monthly
  compute limit.
- `create_all` only adds missing tables. A changed column needs a manual change in Neon.
