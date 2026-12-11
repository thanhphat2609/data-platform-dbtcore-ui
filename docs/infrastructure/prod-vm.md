# Prod (VM)

Defined in `infrastructure/prod/`. **To have GitHub deploy it for you whenever you merge, see [Deploy from GitHub (Azure)](deploy.md).** This page is the same stack by hand; for running it day to day (people, notifications, monitoring, backups, upgrades) see [Run in production](../operations/production.md).

## First time (by hand)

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

Run `scripts/deploy.sh` again; it pulls the images from `.env` and recreates what changed. (The GitHub workflow does not use `deploy.sh`: it builds the images on the VM with `scripts/release.sh <commit>`, and sets `API_IMAGE` and `WEB_IMAGE` in `.env` itself.)

## Security

Run containers are hardened (read-only root, no capabilities, process, CPU and memory limits). The API container mounts the Docker socket to start them, which makes it root-equivalent on the VM: keep the VM for this app alone. Details and the settings: [Run in production → Security](../operations/production.md#security).

## Backups

`scripts/backup.sh` dumps the app database and archives `/var/lib/dbtui/data` with checksums; `systemd/dbtui-backup.timer` runs it daily; `scripts/restore.sh` puts a backup back. Copy backups off the VM, and keep `.env` (above all `DBTUI_SECRET_KEY`, which decrypts stored secrets) and the GitHub App's `.pem` in a secret manager. See [Run in production → Backups](../operations/production.md#backups-and-restore).

## Users, notifications, monitoring

See [Run in production](../operations/production.md): first admin and roles, Slack, webhook and email channels (SMTP settings in `.env`), `/api/v1/ready` and `/api/v1/metrics` for Prometheus.

## Schedules

Jobs' cron schedules run inside the API container (ADR 0006). While the API is down nothing runs; ticks missed by more than 10 minutes are skipped, not replayed, so a deploy never starts yesterday's prod job by surprise. The API logs every start and skip (`docker compose logs api | grep scheduler`).

## GitHub

Optional. Set `DBTUI_GITHUB_WEBHOOK_SECRET` (and the App's ID and key file, for checks) in `.env`; `DBTUI_PUBLIC_URL` is set from `DOMAIN`. The webhook route, `/api/v1/github/webhook`, is reached through Caddy like the rest of the API and refuses any delivery that is not signed with the secret. Setup: [GitHub](github.md).

## Where run data lives

`/var/lib/dbtui` is mounted at the same path in the API container, because run containers are started by the host's Docker daemon and their bind mounts are resolved on the host. `workspaces/` holds per-run checkouts (deleted after each run) and `workspaces/studio/`, each developer's Studio working copy per project (kept; deleted with the project). Their commits are pushed at once, so a lost disk loses only uncommitted edits; `data/` holds logs, artifacts and `ssh/known_hosts` (SSH host keys recorded for deploy-key projects).
