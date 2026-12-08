# Architecture overview

```mermaid
flowchart LR
  user([Browser]) --> caddy["Caddy<br/>HTTPS and routing<br/>(prod only)"]
  ci(["CI, Airflow, scripts"]) -->|"POST /api/v1/runs<br/>Bearer token"| caddy
  gh([GitHub]) -.->|"webhooks (planned)"| caddy
  caddy --> web["web<br/>React + Vite"]
  caddy --> api["api<br/>FastAPI"]
  api --> db[("App database<br/>SQLite: dev<br/>PostgreSQL: prod")]
  api --> runner{{"Runner interface"}}
  runner --> docker["DockerRunner<br/>one container per dbt run"]
  docker --> wh[("Your warehouse")]
```

In non-prod there is no Caddy: the browser talks to Vite, which proxies `/api` to FastAPI.

| Part | Tech | Responsibility |
|---|---|---|
| `apps/web` | React, TypeScript, Vite | UI: runs, jobs, lineage, repositories, settings |
| `apps/api` | FastAPI | REST API, auth (API tokens), scheduling, run records, log streaming |
| Runner | `Runner` protocol, `DockerRunner` | Executes a dbt command in an isolated container |
| App database | SQLite (non-prod), PostgreSQL 16 (prod) | App state (not your warehouse). See [ADR 0004](../adr/0004-sqlite-non-prod-postgres-prod.md) |
| Caddy | Caddy 2 | TLS and routing in prod |

## Principles

- **API-first.** The UI uses the same endpoints that CI and scripts use.
- **Runs are isolated.** Each run is its own container with a pinned dbt version and its own resource limits.
- **Execution is behind an interface.** See [The Runner](runner.md).
- **Secrets never appear in argv or logs.** Warehouse credentials are passed to containers by name only.
