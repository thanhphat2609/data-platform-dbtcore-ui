# Architecture overview

```
Browser ──► Caddy ──► web (React)         static assets
              └─────► api (FastAPI) ──► Postgres        jobs, runs, users, tokens
                          │
                          └──► Runner ──► docker run dbt…   one container per run
                                              │
                                              └──► your warehouse
CI / Airflow / scripts ──► POST /api/v1/runs  (Bearer token)
GitHub ──► webhooks ──► api                   (planned)
```

| Part | Tech | Responsibility |
|---|---|---|
| `apps/web` | React, TypeScript, Vite | UI: runs, jobs, lineage, repositories, settings |
| `apps/api` | FastAPI | REST API, auth (API tokens), scheduling, run records, log streaming |
| Runner | `Runner` protocol, `DockerRunner` | Executes a dbt command in an isolated container |
| Postgres | PostgreSQL 16 | App state (not your warehouse) |
| Caddy | Caddy 2 | TLS and routing in prod |

## Principles

- **API-first.** The UI uses the same endpoints that CI and scripts use.
- **Runs are isolated.** Each run is its own container with a pinned dbt version and its own resource limits.
- **Execution is behind an interface.** See [The Runner](runner.md).
- **Secrets never appear in argv or logs.** Warehouse credentials are passed to containers by name only.
