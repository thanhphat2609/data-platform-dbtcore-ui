# Non-prod (Codespaces)

Defined by `.devcontainer/devcontainer.json` and `infrastructure/non-prod/`.

- **Docker-in-Docker** feature lets `DockerRunner` start run containers inside the Codespace.
- `infrastructure/non-prod/docker-compose.yml` starts app Postgres (`:5432`) and a sample warehouse (`:5433`).
- Ports 5173 (web) and 8000 (api) are forwarded; keep them **private** (the default), because the API can start containers.
- Dev passwords are fine here and must never be reused in prod.

Commands: `make up`, `make down`, `make api`, `make web`, `make test`.
