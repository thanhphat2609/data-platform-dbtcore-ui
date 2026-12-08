# infrastructure

| Folder | Where it runs | What it is |
|---|---|---|
| [`non-prod/`](non-prod/) | GitHub Codespaces (and any local Docker) | Backing services for development: app Postgres and a sample warehouse. API and web run natively with hot reload. Wired up by `.devcontainer/`. |
| [`prod/`](prod/) | One VM | Full stack with Docker Compose: Caddy (HTTPS), web, API, Postgres. Deployed with `scripts/deploy.sh`. |

Docs: [`docs/infrastructure/`](../docs/infrastructure/).
