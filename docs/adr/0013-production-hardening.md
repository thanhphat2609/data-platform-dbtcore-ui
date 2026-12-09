# 0013 Production hardening: locked-down containers, notifications, metrics, backups

Status: accepted (2026-12-09)

**Context.** The app now runs jobs, GitHub checks and a Studio for several people. Running it for real needs four things it lacked: dbt containers that can do as little as possible beyond dbt; a way to hear about failed runs without watching the UI; numbers a monitoring system can alert on; and backups that can be restored.

**Decision.**

- **Hardened run containers** (`DockerRunner`, on by default): `--read-only` root filesystem with a `tmpfs` `/tmp` (dbt's `HOME`), `--cap-drop ALL`, `--security-opt no-new-privileges` and `--pids-limit`, on top of the CPU and memory limits, the non-root user and the mounts that were already there (the project folder and a read-only profile). dbt writes only in the project folder and `/tmp`, so nothing changes for it; tested with real dbt runs, Studio compile, preview and terminal. `DBTUI_RUN_HARDENED=false` turns the root filesystem and capability limits off for images that need them.
- **Notifications per job.** Admins add channels: a Slack incoming webhook, any other webhook (JSON with `event: run.finished`), or email addresses (SMTP set on the server). A channel's URL carries its own credential, so it is encrypted like connection secrets and only its host is ever returned. Each job picks the outcomes (failed, success, cancelled) and the channels. A RunManager listener sends the message when a run ends: it **claims the run first** with a conditional UPDATE on `runs.notified_at`, so a run is reported once even with several API processes or repeated listener calls (ADR 0006's pattern). A failing channel is logged and never affects the run or the other channels; a message is not retried.
- **Metrics** at `/api/v1/metrics` in Prometheus' text format, computed from the app database when scraped, so every API process answers the same: runs by status, each job's latest outcome, duration and last success time, Studio commands running, active users. It needs a token like any read route (a viewer token is enough). `/api/v1/ready` answers without a token and checks the database; the production compose uses it as the API's health check.
- **Backups** with `infrastructure/prod/scripts/backup.sh`: `pg_dump` of the app database (custom format) and a tarball of the run data (logs, artifacts, SSH known hosts), with checksums, kept for `BACKUP_KEEP_DAYS`; a systemd timer runs it daily. `restore.sh` checks the checksums, asks for confirmation, and restores both. The `.env` (with `DBTUI_SECRET_KEY`) is deliberately not in the backup: it belongs in a secret manager, and a backup without the key cannot reveal stored secrets.

**Consequences.**

- The API still starts containers through the host's Docker socket, which is root-equivalent on the VM. Hardening limits what a dbt container can do, not what the API can; a rootless Docker daemon or a separate runner service (behind the same `Runner` interface) remains a follow-up.
- Backups stay on the VM until someone copies them off; the production guide shows how. Run logs and artifacts are never pruned yet, so disk use grows with run history.
- Notification messages say which job failed and link to the run; they never contain logs or data.
- Metrics read the database on each scrape: fine for a scrape every 30–60 seconds and thousands of jobs, not for many scrapers.
