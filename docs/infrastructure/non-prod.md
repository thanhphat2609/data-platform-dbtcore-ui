# Non-prod (Codespaces)

Defined by `.devcontainer/devcontainer.json` and `infrastructure/non-prod/`.

- **Docker-in-Docker** feature lets `DockerRunner` start run containers inside the Codespace.
- The **app database is SQLite** (`apps/api/data/dbtui.db`, git-ignored). Nothing to start; delete the file to reset.
- `infrastructure/non-prod/docker-compose.yml` starts only the sample warehouse (`:5433`) that dbt runs write to.
- dbt runs use Docker exactly as in prod; only the app database differs. See [ADR 0004](../adr/0004-sqlite-non-prod-postgres-prod.md).
- Ports 5173 (web) and 8000 (api) are forwarded; keep them **private** (the default), because the API can start containers.
- Dev passwords are fine here and must never be reused in prod.

Commands: `make up`, `make down`, `make api`, `make web`, `make test`.
