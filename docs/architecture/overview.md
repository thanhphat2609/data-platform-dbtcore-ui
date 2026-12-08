# Architecture overview

```mermaid
flowchart LR
  user([Browser]) --> caddy["Caddy<br/>HTTPS and routing<br/>(prod only)"]
  ci(["CI, Airflow, scripts"]) -->|"POST /api/v1/runs<br/>Bearer token"| caddy
  gh([GitHub]) -.->|"webhooks (planned)"| caddy
  caddy --> web["web<br/>React + Vite"]
  caddy --> api["api<br/>FastAPI"]
  api --> db[("App database<br/>connections (secrets encrypted),<br/>projects, environments, runs<br/>SQLite: dev · PostgreSQL: prod")]
  api --> mgr["RunManager<br/>queue, concurrency limit,<br/>timeout, cancel, logs"]
  mgr -->|"1. git clone branch"| repo[("Your dbt repo")]
  mgr -->|"2. profiles.yml<br/>secrets as env_var()"| runner{{"Runner interface"}}
  runner --> docker["DockerRunner<br/>one container per run<br/>secrets passed as -e NAME"]
  docker -->|"3. dbt build"| wh[("Your warehouse")]
```

In non-prod there is no Caddy: the browser talks to Vite, which proxies `/api` to FastAPI.

## Data model

```mermaid
erDiagram
  CONNECTION ||--o{ ENVIRONMENT : "used by"
  PROJECT ||--o{ ENVIRONMENT : has
  ENVIRONMENT ||--o{ RUN : runs
  CONNECTION {
    string name
    string adapter
    json config
    blob secrets_encrypted
  }
  PROJECT {
    string name
    string git_url
    string subdir
  }
  ENVIRONMENT {
    string name
    string git_branch
    string target_schema
    int threads
  }
  RUN {
    json command
    string status
    string trigger
    string git_sha
    int exit_code
  }
```

## Life of a run

1. `POST /api/v1/runs` with an environment (by id, or by project and environment name) and a dbt command from an allowlist. The run is stored as `queued`.
2. The RunManager waits for a free slot (`DBTUI_MAX_CONCURRENT_RUNS`), then clones the environment's branch (`git clone --depth 1`) into a per-run workspace.
3. It reads the profile name from `dbt_project.yml` and writes a `profiles.yml` with one target named after the environment. Secret fields are written as `{{ env_var('DBTUI_SECRET_<FIELD>') }}`, never as values. See [ADR 0005](../adr/0005-connections-environments-generated-profiles.md).
4. The Runner starts one container. Decrypted secrets are in the docker CLI's environment and passed as `-e NAME`.
5. Output goes to a log file per run; `GET /runs/{id}/logs` streams it over SSE.
6. On exit the run becomes `success`, `failed` or `cancelled`; `run_results.json` and `manifest.json` are kept and the workspace is deleted. Runs left active by an API restart are marked failed at startup.

| Part | Tech | Responsibility |
|---|---|---|
| `apps/web` | React, TypeScript, Vite | UI: runs, jobs, lineage, repositories, settings |
| `apps/api` | FastAPI | REST API, auth (API tokens), connections, projects and environments, run records, log streaming |
| RunManager | asyncio, in the API process | Queue with a concurrency limit, clone, `profiles.yml`, timeout, cancel, log files, artifacts |
| Runner | `Runner` protocol, `DockerRunner` | Executes a dbt command in an isolated container |
| App database | SQLite (non-prod), PostgreSQL 16 (prod) | App state (not your warehouse). See [ADR 0004](../adr/0004-sqlite-non-prod-postgres-prod.md) |
| Caddy | Caddy 2 | TLS and routing in prod |

## Principles

- **API-first.** The UI uses the same endpoints that CI and scripts use.
- **Runs are isolated.** Each run is its own container with a pinned dbt version and its own resource limits.
- **Execution is behind an interface.** See [The Runner](runner.md).
- **Secrets never appear in argv or logs.** Warehouse credentials are passed to containers by name only.
