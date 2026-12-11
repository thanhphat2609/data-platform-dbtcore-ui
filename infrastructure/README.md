# infrastructure

| Folder | Where it runs | What it is |
|---|---|---|
| [`non-prod/`](non-prod/) | GitHub Codespaces (and any local Docker) | Development setup: the app database is a SQLite file and a sample warehouse runs in Docker. API and web run natively with hot reload; dbt runs still use Docker. Wired up by `.devcontainer/`. |
| [`prod/`](prod/) | One VM | Full stack with Docker Compose: Caddy (HTTPS), web, API, Postgres. Deployed by the GitHub **Deploy** workflow (`scripts/release.sh` on the VM; setup in [docs](../docs/infrastructure/deploy.md)) or by hand with `scripts/deploy.sh`; `scripts/backup.sh` and `restore.sh` with a daily `systemd/` timer. |

Docs: [`docs/infrastructure/`](../docs/infrastructure/), and [`docs/operations/production.md`](../docs/operations/production.md) for running prod.
