# Prod (VM)

Defined in `infrastructure/prod/`.

## First time

```bash
sudo bash infrastructure/prod/scripts/vm-setup.sh   # Docker, firewall (22, 80, 443), workspace dir
```

Then, in `infrastructure/prod/`:

```bash
cp .env.example .env    # fill in DOMAIN, tokens, passwords, image tags
bash scripts/deploy.sh
```

Point your DNS `A` record at the VM before the first start so Caddy can get a certificate.

## Updating

Run `scripts/deploy.sh` again; it pulls the images from `.env` and recreates what changed.

## Security trade-off: the Docker socket

The API container mounts `/var/run/docker.sock` so it can start run containers. Anything that can talk to that socket is effectively root on the VM. Mitigations for now: only Caddy is exposed, API tokens are required, and run containers are limited in CPU and memory. If this stops being acceptable, replace the socket with a rootless Docker daemon or a separate runner service (the `Runner` interface makes that a local change).

## Backups

Back up the `pgdata` volume (run history, jobs, users) and keep `.env` in a secret manager. Not automated yet.
