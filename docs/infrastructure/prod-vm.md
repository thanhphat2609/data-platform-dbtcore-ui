# Prod (VM)

Defined in `infrastructure/prod/`.

## First time

```bash
sudo bash infrastructure/prod/scripts/vm-setup.sh   # Docker, firewall (22, 80, 443), /var/lib/dbtui
```

Then, in `infrastructure/prod/`:

```bash
cp .env.example .env    # fill in DOMAIN, tokens, DBTUI_SECRET_KEY, passwords, image tags
bash scripts/deploy.sh
```

Point your DNS `A` record at the VM before the first start so Caddy can get a certificate.

## Updating

Run `scripts/deploy.sh` again; it pulls the images from `.env` and recreates what changed.

## Security trade-off: the Docker socket

The API container mounts `/var/run/docker.sock` so it can start run containers. Anything that can talk to that socket is effectively root on the VM. Mitigations for now: only Caddy is exposed, API tokens are required, and run containers are limited in CPU and memory. If this stops being acceptable, replace the socket with a rootless Docker daemon or a separate runner service (the `Runner` interface makes that a local change).

## Backups

Back up:

- the `pgdata` volume: connections (secrets encrypted), projects, environments, run history;
- `/var/lib/dbtui/data`: run logs and artifacts (`run_results.json`, `manifest.json`);
- `.env`, in a secret manager. **`DBTUI_SECRET_KEY` is the only way to decrypt stored connection secrets and repository credentials**: lose it and every connection password, token and deploy key must be set again;
- the GitHub App's `.pem`, if you use one (GitHub can generate a new one any time).

Not automated yet.

## API tokens

`DBTUI_API_TOKENS` in `.env` are bootstrap tokens: use one to sign in to the UI the first time, then create named tokens in **Settings → API tokens** for CI, Airflow and people, and revoke them there. Keep the bootstrap token in the secret manager, not in day-to-day use.

## Schedules

Jobs' cron schedules run inside the API container (ADR 0006). While the API is down nothing runs; ticks missed by more than 10 minutes are skipped, not replayed, so a deploy never starts yesterday's prod job by surprise. The API logs every start and skip (`docker compose logs api | grep scheduler`).

## GitHub

Optional. Set `DBTUI_GITHUB_WEBHOOK_SECRET` (and the App's ID and key file, for checks) in `.env`; `DBTUI_PUBLIC_URL` is set from `DOMAIN`. The webhook route, `/api/v1/github/webhook`, is reached through Caddy like the rest of the API and refuses any delivery that is not signed with the secret. Setup: [GitHub](github.md).

## Where run data lives

`/var/lib/dbtui` is mounted at the same path in the API container, because run containers are started by the host's Docker daemon and their bind mounts are resolved on the host. `workspaces/` holds per-run checkouts (deleted after each run); `data/` holds logs, artifacts and `ssh/known_hosts` (SSH host keys recorded for deploy-key projects).
