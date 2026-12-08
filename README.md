# data-platform-dbtcore-ui

Self-hosted web UI and API for dbt Core: run and schedule jobs, trigger them via API, monitor runs and logs, explore lineage, and connect GitHub.

> **Status: milestone 2 done.** Connections, projects with environments, saved jobs with cron schedules, API tokens, and dbt runs in Docker with live logs work end to end. GitHub and lineage are next; see the [roadmap](docs/roadmap.md).

Not affiliated with dbt Labs. dbt and dbt Core are trademarks of dbt Labs, Inc.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-runs-dark.png">
  <img alt="Runs dashboard: KPIs and run history with status, environment, commit and duration" src="docs/images/ui-runs-light.png">
</picture>

| Jobs and schedules | Live run logs | API tokens |
|---|---|---|
| ![Jobs with steps, cron schedules in a time zone, next and last run](docs/images/ui-jobs-light.png) | ![Run detail with streamed dbt output of a two-step job](docs/images/ui-run-detail-dark.png) | ![API tokens: created once, listed by prefix, revocable](docs/images/ui-settings-light.png) |

| Projects and environments | Connections (secrets encrypted) |
|---|---|
| ![Project with qa and prod environments](docs/images/ui-projects-light.png) | ![Connections with the password shown as set, never its value](docs/images/ui-connections-light.png) |

## What it does

- **Connections**: warehouse credentials entered in the UI, with fields taken from each dbt adapter's profile. Secrets are encrypted at rest and never returned by the API.
- **Projects and environments**: a project is a git repository (and optional subdirectory). Each environment (for example `qa`, `prod`) picks a branch, a connection, a target schema and threads.
- **Jobs**: a saved list of dbt commands (steps, for example `seed` then `build`) for one environment. Run one now, from CI by name, or on a cron schedule in any time zone.
- **Runs**: each step runs in its own Docker container, in one checkout, in order; the run stops at the first failing step. `dbt deps` runs first when the project has packages.
- **API tokens**: create them in Settings for CI, Airflow and scripts. Only a hash is stored; revoke any time.
- **Monitor**: live logs over SSE, cancel, timeouts, run history with KPIs; `run_results.json` and `manifest.json` are kept per run.
- **Planned**: GitHub (run on PR and merge), lineage graph and test results, users. See the [roadmap](docs/roadmap.md).

## Architecture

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

A run comes from the UI, the API (with an API token) or the scheduler, inside the API process. It takes an environment, clones its branch, writes a `profiles.yml` whose secrets are `{{ env_var('DBTUI_SECRET_...') }}` references, and runs each step in its own container. The decrypted secrets reach only that container's environment. Logs go to a file per run and stream to the UI. In non-prod (Codespaces) there is no Caddy: the browser talks to Vite, which proxies `/api` to FastAPI. More in [docs/architecture](docs/architecture/overview.md).

## Stack

FastAPI (Python) · React + TypeScript + Vite · SQLite (non-prod) / PostgreSQL (prod) · Docker · Caddy. Why: [ADR 0002](docs/adr/0002-stack.md), [ADR 0004](docs/adr/0004-sqlite-non-prod-postgres-prod.md).

## Where things stand

| Area | State | Notes |
|---|---|---|
| Connections (Postgres, Redshift, Snowflake) | Done | Fernet-encrypted secrets (`DBTUI_SECRET_KEY`); values never leave the API |
| Projects and environments | Done | Branch, connection, target schema and threads per environment |
| Runs in Docker | Done | Clone, generated `profiles.yml`, multi-step, auto `dbt deps`, concurrency limit, timeout, cancel, artifacts kept |
| Jobs and schedules | Done | Saved steps per environment; cron in any time zone; skips overlaps and missed ticks |
| API tokens | Done | Created and revoked in the UI; SHA-256 hashes only; last-used time |
| Live logs | Done | SSE stream, ANSI colors, follow mode |
| App database | Done | SQLAlchemy + Alembic; tests run on SQLite and PostgreSQL in CI |
| Web UI | Done for milestone 2 | Runs, run detail, jobs, projects, connections, settings (tokens); light and dark |
| CI | Done | API tests on SQLite + Postgres, migrations with data, a real dbt run in Docker, web build, image builds |
| Codespaces setup (non-prod) | Written, untested on GitHub | Runs locally in the same way (Docker + SQLite) |
| VM deployment (prod) | Images build and start in CI | Not yet deployed to a real VM |
| GitHub, lineage, test results, users | Planned | See the [roadmap](docs/roadmap.md) |

## Repository layout

```
.
├── apps/
│   ├── api/                      FastAPI service
│   │   ├── app/
│   │   │   ├── main.py           app factory: migrations, RunManager, routers
│   │   │   ├── config.py         DBTUI_* settings
│   │   │   ├── auth.py           Bearer API-token check
│   │   │   ├── validation.py     names, git URLs, branches, dbt command allowlist
│   │   │   ├── api/              routes: connections, projects + environments, jobs, runs + logs, tokens
│   │   │   ├── connections/      adapter field specs, secret encryption, profiles.yml generation
│   │   │   ├── db/               SQLAlchemy models (UTC timestamps) and sessions
│   │   │   ├── jobs/             cron schedules and the scheduler
│   │   │   ├── runs/             RunManager (steps, queue, logs, cancel, timeout), run creation, git checkout
│   │   │   └── runner/           Runner protocol + DockerRunner
│   │   ├── migrations/           Alembic
│   │   └── tests/                pytest (unit, API, jobs + scheduler, migrations, Docker runner, opt-in e2e)
│   └── web/                      React + Vite app
│       ├── src/pages/            Runs, RunDetail, Jobs, Projects, Connections, Settings
│       ├── src/components/       StatusBadge, AnsiLine, shared UI
│       ├── src/styles/           design tokens (tokens.css) and app.css
│       └── scripts/              screenshots.mjs (make screenshots)
├── examples/jaffle-mini/         tiny dbt project used by the e2e test and the dev setup
├── infrastructure/
│   ├── non-prod/                 Codespaces/dev: sample warehouse (Docker); app DB is SQLite
│   └── prod/                     one VM: Caddy + web + api + Postgres, deploy scripts
├── .devcontainer/                Codespaces definition (Docker-in-Docker)
├── docs/                         MkDocs site: architecture, infrastructure, design, ADRs, roadmap
├── .github/                      CI workflow, PR template, CODEOWNERS
├── Makefile                      api, web, test, up, down, screenshots
├── mkdocs.yml
└── CLAUDE.md                     guidance for AI coding assistants
```

## Quick start (Codespaces)

Open a codespace on `main`. Then:

```bash
make api   # terminal 1: FastAPI on :8000, SQLite database file
```

```bash
make web   # terminal 2: Vite on :5173
```

```bash
make test
```

Then add the sample warehouse as a connection, the repo itself as a project (`examples/jaffle-mini`), and run `dbt build` or save it as a scheduled job. Step by step: [docs/getting-started/codespaces.md](docs/getting-started/codespaces.md).

## Docs

Start at [docs/index.md](docs/index.md). Preview locally with `uvx --with mkdocs-material mkdocs serve`. Refresh the UI screenshots with `make screenshots` while the API runs with sample data (needs Chromium: `npx playwright install chromium`). Every change that alters the UI or the architecture updates the screenshots and the diagram in the same pull request.
