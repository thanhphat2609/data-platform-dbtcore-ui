# Architecture overview

```mermaid
flowchart LR
  user([Browser]) --> caddy["Caddy<br/>HTTPS and routing<br/>(prod only)"]
  ci(["CI, Airflow, scripts"]) -->|"POST /api/v1/runs<br/>Bearer API token"| caddy
  gh([GitHub]) -.->|"webhooks (planned)"| caddy
  caddy --> web["web<br/>React + Vite"]
  caddy --> api["api<br/>FastAPI"]
  api --> db[("App database<br/>connections (secrets encrypted), projects,<br/>environments, jobs, runs, token hashes<br/>SQLite: dev · PostgreSQL: prod")]
  sched["Scheduler<br/>cron per job, atomic claim"] -->|"due jobs"| mgr
  api --> mgr["RunManager<br/>queue, concurrency limit,<br/>timeout, cancel, logs"]
  mgr -->|"1. git clone branch"| repo[("Your dbt repo")]
  mgr -->|"2. profiles.yml<br/>secrets as env_var()"| runner{{"Runner interface"}}
  runner --> docker["DockerRunner<br/>one container per step<br/>secrets passed as -e NAME"]
  docker -->|"3. dbt deps, seed, build..."| wh[("Your warehouse")]
```

In non-prod there is no Caddy: the browser talks to Vite, which proxies `/api` to FastAPI.

## Data model

```mermaid
erDiagram
  CONNECTION ||--o{ ENVIRONMENT : "used by"
  PROJECT ||--o{ ENVIRONMENT : has
  PROJECT ||--o{ JOB : has
  ENVIRONMENT ||--o{ JOB : "runs in"
  ENVIRONMENT ||--o{ RUN : runs
  JOB |o--o{ RUN : started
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
  JOB {
    string name
    json steps
    string schedule_cron
    string schedule_timezone
    bool schedule_enabled
    datetime next_run_at
  }
  RUN {
    json steps
    string status
    string trigger
    string git_sha
    int exit_code
  }
  API_TOKEN {
    string name
    string token_hash
    string prefix
    datetime last_used_at
    datetime revoked_at
  }
```

All timestamps are stored and returned in UTC with an offset (`UTCDateTime`), on SQLite as on Postgres.

## Life of a run

1. A run is created with trigger `ui`, `api` or `schedule`: `POST /api/v1/runs` with a job (by id, or project and job name), or with an environment and steps (dbt commands from an allowlist); or by the scheduler when a job is due. It is stored as `queued`.
2. The RunManager waits for a free slot (`DBTUI_MAX_CONCURRENT_RUNS`), then clones the environment's branch (`git clone --depth 1`) into a per-run workspace.
3. It reads the profile name from `dbt_project.yml` and writes a `profiles.yml` with one target named after the environment. Secret fields are written as `{{ env_var('DBTUI_SECRET_<FIELD>') }}`, never as values. See [ADR 0005](../adr/0005-connections-environments-generated-profiles.md).
4. If the project has `packages.yml` or `dependencies.yml`, `dbt deps` runs first. Then each step runs in its own container, in the same checkout, in order; the run stops at the first failing step. Decrypted secrets are in the docker CLI's environment and passed as `-e NAME`. The timeout covers all steps.
5. Output goes to a log file per run; `GET /runs/{id}/logs` streams it over SSE.
6. On exit the run becomes `success`, `failed` or `cancelled`; `run_results.json` and `manifest.json` are kept and the workspace is deleted. Runs left active by an API restart are marked failed at startup.

| Part | Tech | Responsibility |
|---|---|---|
| `apps/web` | React, TypeScript, Vite | UI: runs, jobs, lineage, repositories, settings |
| `apps/api` | FastAPI | REST API, auth (API tokens), connections, projects and environments, run records, log streaming |
| RunManager | asyncio, in the API process | Queue with a concurrency limit, clone, `profiles.yml`, steps, timeout, cancel, log files, artifacts |
| Scheduler | asyncio, in the API process | Starts due jobs from their cron schedules. See [ADR 0006](../adr/0006-in-process-scheduler.md) |
| Runner | `Runner` protocol, `DockerRunner` | Executes a dbt command in an isolated container |
| App database | SQLite (non-prod), PostgreSQL 16 (prod) | App state (not your warehouse). See [ADR 0004](../adr/0004-sqlite-non-prod-postgres-prod.md) |
| Caddy | Caddy 2 | TLS and routing in prod |

## Principles

- **API-first.** The UI uses the same endpoints that CI and scripts use.
- **Runs are isolated.** Each run is its own container with a pinned dbt version and its own resource limits.
- **Execution is behind an interface.** See [The Runner](runner.md).
- **Secrets never appear in argv or logs.** Warehouse credentials are passed to containers by name only.
