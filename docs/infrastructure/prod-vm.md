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
- `.env`, in a secret manager. **`DBTUI_SECRET_KEY` is the only way to decrypt stored connection secrets**: lose it and every connection password must be entered again.

Not automated yet.

## Where run data lives

`/var/lib/dbtui` is mounted at the same path in the API container, because run containers are started by the host's Docker daemon and their bind mounts are resolved on the host. `workspaces/` holds per-run checkouts (deleted after each run); `data/` holds logs and artifacts.
