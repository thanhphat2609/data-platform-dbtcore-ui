# Run in production

What to do once the stack is deployed on its VM ([Deploy on a VM](../infrastructure/prod-vm.md)): people and tokens, notifications, monitoring, backups, upgrades and security. Commands run on the VM in `infrastructure/prod/`.

## Checklist

- [ ] DNS points at the VM; the UI opens over HTTPS.
- [ ] The first admin is created; people are added in **Users** with the smallest role they need.
- [ ] `DBTUI_SECRET_KEY`, the bootstrap tokens and the database password are in a secret manager.
- [ ] Each job that matters reports failures to a channel (**Settings → Notifications**, then the job).
- [ ] Prometheus scrapes `/api/v1/metrics`; alerts are set for failed and late jobs.
- [ ] The daily backup timer runs, and backups are copied off the VM. A restore has been tried once.
- [ ] Run containers are hardened (`DBTUI_RUN_HARDENED=true`, the default).

## People and API tokens

Open the UI after the first deploy: it asks for the first admin, and for one of the bootstrap tokens in `DBTUI_API_TOKENS` to prove you run the server. Then add people in **Users**:

| Role | Can |
|---|---|
| viewer | See runs, jobs, lineage, projects |
| developer | Also run, cancel and edit jobs, and use the Studio (own branch, own schema) |
| admin | Also manage connections, projects, users, notification channels, the audit log |

CI, Airflow and scripts use named tokens from **Settings → API tokens**, limited to one project where they can be. Keep the bootstrap tokens in the secret manager, not in daily use. Every change made through the API, and every sign-in, is in **Audit log** ([ADR 0010](../adr/0010-users-roles-and-audit.md)).

Sessions last `DBTUI_SESSION_HOURS` (default 168, one week). The session cookie is HTTPS-only when `DBTUI_PUBLIC_URL` starts with `https://` (set from `DOMAIN`).

## Notifications

1. **Settings → Notifications** (admins): add a channel.
    - **Slack**: create a Slack app with an *Incoming webhook* for the channel, paste its URL (`https://hooks.slack.com/services/…`).
    - **Webhook**: any HTTPS endpoint (Teams workflow, PagerDuty Events, your own service). It receives `POST` JSON: `{"event": "run.finished", "run": {"id", "status", "job", "project", "environment", "trigger", "started_at", "finished_at", "error", "failed_tasks", "url"}, "text": "…"}`.
    - **Email**: addresses, comma separated. Set the SMTP server first in `.env` (`DBTUI_SMTP_HOST`, `DBTUI_SMTP_PORT`, `DBTUI_SMTP_SECURITY` = `starttls`, `tls` or `none`, `DBTUI_SMTP_USER`, `DBTUI_SMTP_PASSWORD`, `DBTUI_SMTP_FROM`) and redeploy.
2. **Test** sends a sample message: a wrong URL or SMTP setting shows here, not at 2 a.m.
3. In each job, under **Notifications**, tick the outcomes (usually *Failed*) and the channels.

URLs are stored encrypted with `DBTUI_SECRET_KEY` and only their host is shown again. Each finished run is reported once ([ADR 0013](../adr/0013-production-hardening.md)); a channel that is down is logged (`docker compose logs api | grep notifications`) and the message is not retried. Messages carry the job, outcome, failed tasks and a link to the run, never logs or data.

## Monitoring

**Health.** `GET /api/v1/health` says the process is up; `GET /api/v1/ready` also checks the app database (503 when it does not answer). Neither needs a token. The compose file uses `/ready` as the API's health check: `docker compose ps` shows `healthy`.

**Metrics.** `GET /api/v1/metrics` returns Prometheus metrics; create a viewer token for the scraper.

```yaml
# prometheus.yml
scrape_configs:
  - job_name: dbtui
    scheme: https
    metrics_path: /api/v1/metrics
    authorization: {credentials_file: /etc/prometheus/dbtui-token}
    static_configs: [{targets: ["dbt.example.com"]}]
```

| Metric | Meaning |
|---|---|
| `dbtui_runs{status}` | Runs in the history by status; `queued` and `running` are the current ones |
| `dbtui_job_last_run_failed{project,job}` | 1 when the job's latest finished run failed or was cancelled |
| `dbtui_job_last_success_timestamp_seconds{project,job}` | When the job last succeeded |
| `dbtui_job_last_run_duration_seconds{project,job}` | How long its latest run took |
| `dbtui_studio_commands_running` | Studio terminal commands running now |
| `dbtui_users_active`, `dbtui_info{version}` | People who can sign in; the API version |

```yaml
# alert rules
groups:
  - name: dbtui
    rules:
      - alert: DbtJobFailed
        expr: dbtui_job_last_run_failed == 1
        for: 5m
      - alert: DbtJobLate  # no success for two days
        expr: time() - dbtui_job_last_success_timestamp_seconds > 2 * 86400
      - alert: DbtRunsPilingUp
        expr: dbtui_runs{status="queued"} > 10
        for: 30m
      - alert: DbtuiDown
        expr: up{job="dbtui"} == 0
        for: 5m
```

**Logs.** `docker compose logs -f api` shows runs starting and ending, the scheduler, GitHub checks and notifications. Each run's own output is in the UI and in `/var/lib/dbtui/data/logs/`.

## Backups and restore

What matters: the app database (connections with encrypted secrets, projects, jobs, run history, users), the run data in `/var/lib/dbtui/data` (logs, artifacts that feed lineage, SSH known hosts) and the `.env`. Studio working copies are not backed up: their commits are pushed when made.

```bash
sudo bash scripts/backup.sh   # BACKUP_DIR/<UTC time>/: dbtui.dump, data.tar.gz, SHA256SUMS
```

Every day, with systemd (adjust the path in the service file to where `infrastructure/prod` is):

```bash
sudo cp systemd/dbtui-backup.service systemd/dbtui-backup.timer /etc/systemd/system/
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now dbtui-backup.timer
```

Backups older than `BACKUP_KEEP_DAYS` (default 14) are deleted. They sit on the same disk until you copy them away, for example after each backup with `rclone copy /var/backups/dbtui remote:dbtui-backups` or `aws s3 sync`. Folders are readable by root only.

**`DBTUI_SECRET_KEY` is not in the backup.** Keep `.env` in a secret manager. Without the key, a restored database still works, but every connection password, repository credential and notification URL must be entered again.

Restore (stops the API, replaces the database and the run data, starts it again; asks before changing anything):

```bash
sudo bash scripts/restore.sh /var/backups/dbtui/20261209T023000Z
```

Try it once on a spare VM: deploy, copy the backup and `.env`, restore, sign in.

## Upgrades

If GitHub deploys for you ([Deploy from GitHub](../infrastructure/deploy.md)), an upgrade is a merge to `main`; to go back, run the **deploy** workflow with an older commit. Take a backup first when the new version adds a database migration. By hand:

```bash
bash scripts/backup.sh && bash scripts/deploy.sh
```

`deploy.sh` pulls the images named in `.env` and recreates what changed. Database migrations run when the API starts. Pin image tags in `.env` (not `latest`) so a deploy changes only what you chose; to roll back, set the previous tags and restore the backup taken before the upgrade if its migrations changed the database. Runs in progress during a restart are marked failed (and reported, if their job asks for failures); the scheduler skips ticks missed by more than 10 minutes rather than replaying them.

## Security

- **Run containers** are hardened by default: read-only root filesystem, a private `/tmp`, no Linux capabilities, no privilege gain, process, CPU and memory limits (`DBTUI_RUN_CPUS`, `DBTUI_RUN_MEMORY`). Only the project folder and a read-only `profiles.yml` are mounted; warehouse secrets arrive as environment variables by name. Set `DBTUI_RUN_HARDENED=false` only for a dbt image that must write elsewhere.
- **The Docker socket** is mounted in the API container so it can start run containers: anything that controls the API process controls the VM. Only Caddy is exposed; every route needs a session or token; keep the VM for this app alone. A rootless Docker daemon or a separate runner service is on the [roadmap](../roadmap.md).
- **Secrets** (connection passwords, repository credentials, notification URLs) are encrypted at rest with `DBTUI_SECRET_KEY` and never returned by the API. Rotate the bootstrap tokens by editing `.env` and redeploying.
- **Firewall**: `vm-setup.sh` allows only 22, 80 and 443. The app database has no published port.

## More settings

Set these in `.env` (with the deploy workflow: as GitHub variables of the same name; see [Deploy from GitHub](../infrastructure/deploy.md)). The defaults suit one VM.

| Variable | Default | What it does |
|---|---|---|
| `DBTUI_RUN_TIMEOUT_SECONDS` | `3600` | How long one run may take before it is stopped |
| `DBTUI_STUDIO_TIMEOUT_SECONDS` | `300` | How long one Studio compile, preview or terminal command may take |
| `DBTUI_RUN_PIDS_LIMIT` | `512` | Process limit of a run container |

The API also has settings the production stack fixes on purpose: the checkout folder (`DBTUI_WORKSPACE_DIR`, the same path inside and outside the container), the scheduler (`DBTUI_SCHEDULER_ENABLED`, on), the session cookie (`DBTUI_COOKIE_SECURE`, HTTPS-only because the site is HTTPS), local-path repositories (`DBTUI_ALLOW_LOCAL_REPOS`, off) and passing host variables to runs (`DBTUI_RUN_ENV_PASSTHROUGH`, unused: connections carry their own secrets). They are described in `apps/api/app/config.py`.

## Troubleshooting

| Symptom | Look at |
|---|---|
| `docker compose ps` shows the API `unhealthy` | `docker compose logs api`; is Postgres up (`docker compose ps postgres`)? |
| Runs stay `queued` | `DBTUI_MAX_CONCURRENT_RUNS`, and whether another run of the same job is running (runs of one job take turns) |
| A run fails before dbt starts | The run's log: clone errors (repository access, **Projects → Check access**), missing dbt image |
| `Read-only file system` in a run | A dbt package or image writing outside the project folder: fix it, or set `DBTUI_RUN_HARDENED=false` |
| A new connection does not work | **Connections → Test connection**: dbt's own message (host, password, firewall) |
| "Unable to find image", then "pull access denied", for MySQL or SQL Server | The image is built on the VM at deploy (`release.sh`), or by `make dbt-images`: [dbt images](../infrastructure/dbt-images.md) |
| No notification | **Test** on the channel; the job's outcomes and channels; `docker compose logs api \| grep notifications` |
| "Stored secrets cannot be decrypted" | `DBTUI_SECRET_KEY` differs from the one the data was saved with |
