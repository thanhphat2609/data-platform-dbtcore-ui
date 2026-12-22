# Architecture overview

```mermaid
flowchart LR
  user([Browser]) --> caddy["Caddy<br/>HTTPS and routing<br/>(prod only)"]
  ci(["CI, Airflow, scripts"]) -->|"POST /api/v1/runs<br/>Bearer API token"| caddy
  gh([GitHub]) -->|"webhooks: pull_request, push<br/>signed with the webhook secret"| caddy
  actions(["GitHub Actions<br/>Deploy after CI passes on main"]) -.->|"SSH: copy sources, build images on the VM,<br/>start the stack, check /ready"| caddy
  prom(["Prometheus"]) -->|"GET /api/v1/metrics<br/>Bearer API token"| caddy
  caddy --> web["web<br/>React + Vite"]
  caddy --> api["api<br/>FastAPI"]
  api --> studio["Studio<br/>a git working copy per person,<br/>files, commit + push, pull requests"]
  studio -->|"clone, push<br/>(credentials by env)"| repo
  studio -->|"compile, preview, terminal<br/>own dev schema"| runner
  api --> ctest["Test connection<br/>dbt debug on a scratch project"]
  ctest --> runner
  api --> authz["Sign-in and roles<br/>session cookies, API tokens,<br/>one role table, audit log"]
  api --> db[("App database<br/>connections and repo credentials (encrypted),<br/>projects, environments, jobs + task DAGs,<br/>runs + task state, users, session and token hashes,<br/>audit log, Studio branches, notification channels<br/>SQLite: dev · PostgreSQL: prod")]
  api --> hooks["GitHub webhooks<br/>PR and merge triggers<br/>forks skipped"]
  hooks -->|"PR / merge runs"| mgr
  sched["Scheduler<br/>cron per job, atomic claim"] -->|"due jobs"| mgr
  deps["Job dependencies<br/>run after other jobs,<br/>atomic claim"] -->|"downstream jobs"| mgr
  mgr -.->|"run succeeded"| deps
  api --> mgr["RunManager<br/>queue, concurrency limit,<br/>one run per job at a time"]
  mgr --> dag["Task DAG executor<br/>parallel tasks, retries,<br/>upstream_failed, timeout, cancel"]
  mgr -->|"1. git clone branch or commit<br/>deploy key, token or GitHub App"| repo[("Your dbt repo")]
  dag -->|"2. profiles.yml<br/>secrets as env_var()"| runner{{"Runner interface"}}
  runner --> docker["DockerRunner<br/>one container per task,<br/>read-only root, no capabilities,<br/>secrets passed as -e NAME"]
  docker -->|"3. dbt deps, seed, build..."| wh[("Your warehouse")]
  mgr -.->|"check runs (GitHub App)"| gh
  mgr -.->|"finished runs"| notify["Notifications<br/>per job: outcomes and channels,<br/>sent once per run"]
  notify --> chans(["Slack, webhooks, email"])
  backup["backup.sh, daily<br/>pg_dump + run data"] -.-> db
  dag -->|"4. manifest.json, run_results.json"| arts[("Artifacts<br/>per run and task")]
  arts --> lin["Lineage and results<br/>latest manifest per environment,<br/>newest result per node"]
  api --> lin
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
  JOB ||--o{ JOB_DEPENDENCY : "runs after"
  RUN ||--o{ RUN_TASK : has
  USER ||--o{ USER_SESSION : "signed in"
  USER ||--o{ API_TOKEN : owns
  PROJECT |o--o{ API_TOKEN : "limits"
  USER ||--o{ STUDIO_WORKSPACE : "works in"
  PROJECT ||--o{ STUDIO_WORKSPACE : "cloned in"
  ENVIRONMENT |o--o{ STUDIO_WORKSPACE : "connection for"
  USER ||--o{ STUDIO_COMMAND : "runs"
  PROJECT ||--o{ STUDIO_COMMAND : "in"
  JOB ||--o{ JOB_NOTIFICATION : "reports to"
  NOTIFICATION_CHANNEL ||--o{ JOB_NOTIFICATION : "used by"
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
    string git_auth
    blob git_secret_encrypted
    string git_public_key
  }
  ENVIRONMENT {
    string name
    string git_branch
    string target_schema
    int threads
  }
  JOB {
    string name
    json tasks
    int max_parallel
    datetime deps_since
    string schedule_cron
    string schedule_timezone
    bool schedule_enabled
    datetime next_run_at
    bool run_on_pull_request
    bool run_on_merge
    json notify_on
  }
  USER {
    string email
    string name
    string role
    string password_hash
    datetime disabled_at
  }
  USER_SESSION {
    string token_hash
    datetime expires_at
  }
  STUDIO_WORKSPACE {
    string branch
    string base_branch
    string dev_schema
  }
  NOTIFICATION_CHANNEL {
    string name
    string kind
    blob url_encrypted
    json recipients
  }
  STUDIO_COMMAND {
    json command
    string branch
    string dev_schema
    string status
    int exit_code
  }
  AUDIT_EVENT {
    datetime at
    string actor_name
    string action
    string target_id
  }
  JOB_DEPENDENCY {
    string job_id
    string upstream_job_id
  }
  RUN {
    json steps
    string status
    string trigger
    string triggered_by_run_id
    string created_by
    int max_parallel
    string git_sha
    string requested_sha
    int pull_request
    string target_schema
    bigint github_check_run_id
    int exit_code
  }
  RUN_TASK {
    string key
    json command
    json depends_on
    string status
    int attempts
    int exit_code
  }
  API_TOKEN {
    string name
    string token_hash
    string prefix
    string role
    string project_id
    datetime last_used_at
    datetime revoked_at
  }
```

All timestamps are stored and returned in UTC with an offset (`UTCDateTime`), on SQLite as on Postgres.

## Life of a run

1. A run is created with trigger `ui`, `api`, `schedule`, `pull_request`, `merge` or `dependency`: `POST /api/v1/runs` with a job (by id, or project and job name), or with an environment and tasks or steps (dbt commands from an allowlist); by the scheduler when a job is due; by a GitHub webhook (see [GitHub](../infrastructure/github.md)); or when every job it runs after has succeeded. It is stored as `queued` with one `run_tasks` row per task.
2. The RunManager waits until no other run of the same job is active (pull request runs excepted) and for a free slot (`DBTUI_MAX_CONCURRENT_RUNS`), then fetches the code into a per-run workspace: the tip of the environment's branch, or, for GitHub-triggered runs, the exact commit. Credentials come from the project's repository access (deploy key, token or GitHub App) and reach git through its environment and a 0600 key file, never argv; the key file is deleted after the fetch.
3. It reads the profile name from `dbt_project.yml` and writes a `profiles.yml` with one target named after the environment, in the environment's schema (pull request runs use `<schema>_pr_<number>`). Secret fields are written as `{{ env_var('DBTUI_SECRET_<FIELD>') }}`, never as values. See [ADR 0005](../adr/0005-connections-environments-generated-profiles.md).
4. If the project has `packages.yml` or `dependencies.yml` and no task runs `dbt deps`, an `auto-deps` task runs before the others. Then the tasks run as a DAG ([ADR 0008](../adr/0008-task-dags-and-job-dependencies.md)): a task starts once the tasks it depends on have succeeded, up to the run's parallelism, each in its own container in the same checkout with its own `target/<task>` and `logs/<task>`. A failed task is retried if it has retries left; otherwise the tasks after it become `upstream_failed` while other branches go on. Decrypted secrets are in the docker CLI's environment and passed as `-e NAME`. The timeout covers the whole run; cancel stops every running task.
5. Output goes to a log file per run, each task's lines prefixed with `[task]`; `GET /runs/{id}/logs` streams it over SSE (`?task=` for one task).
6. On exit the run becomes `success`, `failed` (any task failed) or `cancelled`; each task's `run_results.json` and `manifest.json` are kept and the workspace is deleted. A successful run, except a pull request run, starts the jobs that run after its job once all their upstream jobs have succeeded. Runs left active by an API restart are marked failed at startup.
7. With the GitHub App, a GitHub-triggered run is mirrored to a check run on its commit: queued, in progress, then success, failure or cancelled, with a link back to the run.
8. The kept artifacts feed the run's results table (`GET /runs/{id}/results`) and the environment's lineage (`GET /environments/{id}/lineage`): the newest manifest of its recent non-pull-request runs, with each node's newest result. See [ADR 0009](../adr/0009-lineage-from-run-artifacts.md).

| Part | Tech | Responsibility |
|---|---|---|
| `apps/web` | React, TypeScript, Vite, CodeMirror | UI: runs, jobs, lineage, Studio, repositories, settings |
| `apps/api` | FastAPI | REST API, auth (API tokens), connections, projects and environments, run records, log streaming |
| RunManager | asyncio, in the API process | Queue with a concurrency limit, one run per job at a time, clone, `profiles.yml`, log files |
| Task DAG executor | asyncio (`dag_executor`, `orchestrator`) | Tasks in dependency order and in parallel, retries, `upstream_failed`, timeout, cancel, artifacts |
| Job dependencies | RunManager listener | Starts jobs whose upstream jobs have all succeeded; claimed atomically across processes |
| Sign-in and roles | `app/auth.py`, `app/users` | Sessions and API tokens, one role table per route, project-scoped tokens, audit log. See [ADR 0010](../adr/0010-users-roles-and-audit.md) |
| Studio | `app/studio`, `api/studio*.py` | A git working copy per person and project: files, diff, commit and push, pull, pull requests; compile and preview through the Runner in the person's schema. See [ADR 0011](../adr/0011-studio-working-copies.md) |
| Lineage and results | `app/artifacts` | Parses kept `manifest.json` and `run_results.json` (cached); lineage, node details, run results |
| Scheduler | asyncio, in the API process | Starts due jobs from their cron schedules. See [ADR 0006](../adr/0006-in-process-scheduler.md) |
| GitHub | webhook route, `GitHubApp` client, `CheckReporter` | Pull request and merge triggers, check runs, App installation tokens. See [ADR 0007](../adr/0007-github-integration.md) |
| Runner | `Runner` protocol, `DockerRunner` | Executes a dbt command in an isolated container (runs, and Studio compile, preview and terminal commands): read-only root, no Linux capabilities, CPU, memory and process limits |
| Notifications | `app/notifications`, RunManager listener | Reports finished job runs to Slack, webhooks or email, per job's outcomes; claimed once per run (`notified_at`). See [ADR 0013](../adr/0013-production-hardening.md) |
| Operations | `app/ops`, `infrastructure/prod/scripts` | Prometheus metrics, readiness for health checks, backup and restore. See [Run in production](../operations/production.md) |
| App database | SQLite (non-prod), PostgreSQL 16 (prod) | App state (not your warehouse). See [ADR 0004](../adr/0004-sqlite-non-prod-postgres-prod.md) |
| Caddy | Caddy 2 | TLS and routing in prod |

## Principles

- **API-first.** The UI uses the same endpoints that CI and scripts use.
- **Runs are isolated.** Each run is its own container with a pinned dbt version and its own resource limits.
- **Execution is behind an interface.** See [The Runner](runner.md).
- **Closed by default.** Every route needs a role; a new write route is admin-only until the policy table says otherwise.
- **Secrets never appear in argv or logs.** Warehouse credentials are passed to containers by name only; git credentials reach git through its environment and a temporary key file.
