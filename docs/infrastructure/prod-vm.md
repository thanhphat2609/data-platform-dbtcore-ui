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

## Users and API tokens

Open the UI after the first deploy: it asks you to create the first admin, and for one of the bootstrap tokens in `DBTUI_API_TOKENS` to prove you run the server. Then add people in **Users** (viewer, developer or admin) and have CI and Airflow use named tokens from **Settings → API tokens**, limited to one project where they can be. The bootstrap tokens keep admin rights without a user: keep them in the secret manager, not in day-to-day use. Everything changed through the API, and every sign-in, is in **Audit log**. See [ADR 0010](../adr/0010-users-roles-and-audit.md).

Sessions last `DBTUI_SESSION_HOURS` (default 168, one week). The session cookie is HTTPS-only when `DBTUI_PUBLIC_URL` starts with `https://` (set from `DOMAIN`), or with `DBTUI_COOKIE_SECURE=true`.

## Schedules

Jobs' cron schedules run inside the API container (ADR 0006). While the API is down nothing runs; ticks missed by more than 10 minutes are skipped, not replayed, so a deploy never starts yesterday's prod job by surprise. The API logs every start and skip (`docker compose logs api | grep scheduler`).

## GitHub

Optional. Set `DBTUI_GITHUB_WEBHOOK_SECRET` (and the App's ID and key file, for checks) in `.env`; `DBTUI_PUBLIC_URL` is set from `DOMAIN`. The webhook route, `/api/v1/github/webhook`, is reached through Caddy like the rest of the API and refuses any delivery that is not signed with the secret. Setup: [GitHub](github.md).

## Where run data lives

`/var/lib/dbtui` is mounted at the same path in the API container, because run containers are started by the host's Docker daemon and their bind mounts are resolved on the host. `workspaces/` holds per-run checkouts (deleted after each run) and `workspaces/studio/`, each developer's Studio working copy per project (kept; deleted with the project). Their commits are pushed at once, so a lost disk loses only uncommitted edits; `data/` holds logs, artifacts and `ssh/known_hosts` (SSH host keys recorded for deploy-key projects).
