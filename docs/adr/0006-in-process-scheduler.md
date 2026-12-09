# 0006 Scheduler inside the API process

Status: accepted (2026-12-08)

**Context.** Jobs need cron schedules. Options: a separate scheduler service (or Celery beat, APScheduler with a job store), the host's cron calling the API, or a loop inside the API process. The team is small, prod is one VM, and runs already execute in the API process (the RunManager).

**Decision.**

- A `Scheduler` task runs in the API process and polls every `DBTUI_SCHEDULER_POLL_SECONDS` (30) for enabled jobs whose `next_run_at` has passed.
- `next_run_at` is stored on the job and computed with croniter in the job's time zone (any IANA name), so schedules follow daylight-saving changes.
- A due job is **claimed** with a conditional update: `UPDATE jobs SET next_run_at = <following> WHERE id = ? AND next_run_at = <value read>`. Only one process can win, with plain portable SQL (ADR 0004: no row locks or `SKIP LOCKED`).
- A tick is **skipped** when the job's previous run is still queued or running (no pile-up), or when the tick is more than 10 minutes late, for example because the API was down. Starting a missed nightly prod run hours later is more surprising than skipping it; the next tick runs normally. Skips are logged.

**Consequences.**

- No extra service to deploy or monitor; schedules stop when the API stops, like runs do.
- Precision is the poll interval (up to 30 s late), which is fine for dbt jobs.
- Running several API replicas is safe for scheduling (claims are atomic), but runs are still tied to the process that started them (cancel and logs). Moving runs to separate workers is the next step if one VM stops being enough; the `Runner` interface (ADR 0003) and the claim pattern both carry over.
- Missed ticks are skipped, not replayed. A "catch up" option per job can be added later if someone needs it.
