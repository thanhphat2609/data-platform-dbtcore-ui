# Codemap

Keep this file current: search it before working in an unfamiliar area.

```
apps/api/
  app/main.py                  create_app(): settings, migrations, RunManager, routers, lifespan
  app/config.py                Settings from DBTUI_* environment variables
  app/auth.py                  Bearer API-token check: DBTUI_API_TOKENS, or stored token hashes
  app/validation.py            Project names, git URLs, branches, subdirs, dbt command allowlist
  app/api/deps.py              Request-scoped DB session, settings, RunManager
  app/api/connections.py       /adapters, /connections (secrets write-only)
  app/api/projects.py          /projects (+ repository access, /check-access)
  app/api/environments.py      /projects/{id}/environments, /environments/{id}
  app/api/jobs.py              /jobs: tasks (DAG), parallelism, run_after (other jobs), cron, GitHub triggers
  app/api/runs.py              /runs (job, or environment + tasks/steps), /runs/{id}, /cancel, /logs (SSE, ?task=)
  app/api/run_schemas.py       RunIn, RunOut (with per-task state), run_query
  app/api/tokens.py            /tokens: create (token shown once), list, revoke
  app/api/github.py            /github (status) and /github/webhook (signed; no API token)
  app/connections/adapters.py  Adapter field specs (postgres, redshift, snowflake), default images
  app/connections/secrets.py   SecretBox: Fernet encryption with DBTUI_SECRET_KEY
  app/connections/profiles.py  profiles.yml generation (secrets as env_var references)
  app/db/models.py             Connection, Project, Environment, Job, JobDependency, Run, RunTask, ApiToken; UTCDateTime
  app/git/access.py            Repository access: deploy keys, tokens, App; git env (no argv secrets); URL parsing
  app/git/project_access.py    Setting a project's repository access (API side); GitHub repo of a project
  app/github/client.py         GitHubApp: app JWT (RS256), installation tokens (cached), check runs
  app/github/webhooks.py       Signature check; pull_request and push -> runs (forks and drafts skipped)
  app/github/checks.py         CheckReporter: mirrors GitHub-triggered runs to check runs (idempotent sync)
  app/db/session.py            Engine (SQLite pragmas), Alembic upgrade/downgrade, session factory
  app/jobs/schedule.py         Cron validation, time zones, next fire time (croniter)
  app/jobs/scheduler.py        Scheduler: polls due jobs, atomic claim, skips overlaps and missed ticks
  app/jobs/dag.py              Task validation (keys, cycles, retries), topological order, steps -> chain
  app/jobs/dependencies.py     Jobs that run after jobs: cycle check, DependencyTrigger listener (atomic claim)
  app/runs/manager.py          RunManager: queue, per-job serialization, cancel, logs, listeners, outcome
  app/runs/execution.py        prepare(): checkout + profiles.yml; run_container(): one dbt container
  app/runs/orchestrator.py     RunTasks: one run's tasks (retries, target/<task>, [task] log prefix, timeout)
  app/runs/dag_executor.py     execute_dag(): pure asyncio DAG executor (parallel, upstream_failed, stop)
  app/runs/tasks_store.py      run_tasks rows: create, update status/attempts, cancel unfinished
  app/runs/create.py           Run creation with tasks (shared by API, scheduler, webhooks, job dependencies)
  app/runs/checkout.py         Git: shallow clone of a branch or fetch of one commit; ls-remote branches
  app/runner/base.py           Runner protocol, RunSpec, RunResult, RunStatus
  app/runner/docker.py         DockerRunner + build_docker_command (pure, unit-tested)
  migrations/                  Alembic (render_as_batch for SQLite); 0004 = tasks, run_tasks, job_dependencies
  tests/conftest.py            FakeRunner, temp git repos, settings (SQLite or DBTUI_TEST_DATABASE_URL), GitHub fixtures
  tests/github_support.py      Fake GitHub (httpx.MockTransport), signed webhook delivery, helpers
  tests/test_jobs.py           Jobs, steps, scheduler ticks, API tokens, UTC timestamps
  tests/test_dag.py            Task validation and the DAG executor (no database)
  tests/test_orchestration.py  Parallel tasks, retries, cancel, job dependencies, per-job serialization
  tests/test_github_webhooks.py Webhooks (PRs, merges, forks), check runs against a fake GitHub
  tests/test_repo_access.py    Deploy keys, tokens, GitHub App access, check-access
  tests/test_migrations.py     Upgrade a database holding data, then downgrade
  tests/test_docker_runner.py  DockerRunner against a fake docker CLI
  tests/test_docker_e2e.py     Real dbt in Docker (opt-in: pytest -m docker)
apps/web/
  src/App.tsx                  Router and shell (sidebar nav, project switcher)
  src/project.tsx              Selected project (localStorage); Runs, Jobs and Projects show only it
  src/api.ts                   Typed API client, token storage, SSE log reader
  src/format.ts                Durations, relative times, steps parsing, schedule presets, trigger labels, GitHub links
  src/pages/                   RunsPage, RunDetailPage (task graph, log per task), JobsPage, ProjectsPage, ...
  src/pages/jobs/              JobForm, TaskEditor (tasks + live graph), JobCells (schedule, triggers)
  src/pages/projects/          NewProjectForm, RepoAccess, AccessFields, EnvironmentForm
  src/components/              StatusBadge, AnsiLine (ANSI colors via tokens), DagGraph (tasks/jobs), ui.tsx
  src/styles/tokens.css        Design tokens (light + dark + run-status + log colors)
  src/styles/*.css             base, controls, content, features, orchestration: styles that consume the tokens
  scripts/screenshots.mjs      Captures docs/images/ui-*-{light,dark}.png (make screenshots)
  Caddyfile                    Serves the built SPA in the web image
scripts/check_structure.py     Line length (120) and file size limits (300 app / 400 tests), run in CI
examples/jaffle-mini/          Tiny dbt project (seeds, 3 models, 7 tests) for e2e and dev
infrastructure/
  non-prod/                    docker-compose (sample warehouse; app DB is SQLite), post-create script
  prod/                        docker-compose (Caddy, web, api, Postgres), Caddyfile, deploy scripts
.devcontainer/                 Codespaces definition
docs/images/                   UI screenshots (generated; do not edit by hand)
