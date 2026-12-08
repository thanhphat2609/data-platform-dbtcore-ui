# data-platform-dbtcore-ui

Self-hosted web UI and API for dbt Core: run and schedule jobs, trigger them via API, monitor runs and logs, explore lineage, and connect GitHub.

> **Status: milestone 1 done.** Connections, projects with environments, and dbt runs in Docker with live logs work end to end. Scheduling, GitHub and lineage are next; see the [roadmap](docs/roadmap.md).

Not affiliated with dbt Labs. dbt and dbt Core are trademarks of dbt Labs, Inc.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-runs-dark.png">
  <img alt="Runs dashboard: KPIs and run history with status, environment, commit and duration" src="docs/images/ui-runs-light.png">
</picture>

| Live run logs | Projects and environments | Connections (secrets encrypted) |
|---|---|---|
| ![Run detail with streamed dbt output](docs/images/ui-run-detail-dark.png) | ![Project with qa and prod environments](docs/images/ui-projects-light.png) | ![Connections with the password shown as set, never its value](docs/images/ui-connections-light.png) |

## What it does

- **Connections**: warehouse credentials entered in the UI, with fields taken from each dbt adapter's profile. Secrets are encrypted at rest and never returned by the API.
- **Projects and environments**: a project is a git repository (and optional subdirectory). Each environment (for example `qa`, `prod`) picks a branch, a connection, a target schema and threads.
- **Runs**: start `dbt build`, `run`, `test`... in an environment from the UI or the API. Each run is its own Docker container with a generated `profiles.yml`.
- **Monitor**: live logs over SSE, cancel, timeouts, run history with KPIs; `run_results.json` and `manifest.json` are kept per run.
- **Planned**: schedules, GitHub (run on PR and merge), lineage graph, users. See the [roadmap](docs/roadmap.md).

## Architecture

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

A run takes an environment, clones its branch, writes a `profiles.yml` whose secrets are `{{ env_var('DBTUI_SECRET_...') }}` references, and starts one container. The decrypted secrets reach only that container's environment. Logs go to a file per run and stream to the UI. In non-prod (Codespaces) there is no Caddy: the browser talks to Vite, which proxies `/api` to FastAPI. More in [docs/architecture](docs/architecture/overview.md).

## Stack

FastAPI (Python) · React + TypeScript + Vite · SQLite (non-prod) / PostgreSQL (prod) · Docker · Caddy. Why: [ADR 0002](docs/adr/0002-stack.md), [ADR 0004](docs/adr/0004-sqlite-non-prod-postgres-prod.md).

## Where things stand

| Area | State | Notes |
|---|---|---|
| Connections (Postgres, Redshift, Snowflake) | Done | Fernet-encrypted secrets (`DBTUI_SECRET_KEY`); values never leave the API |
| Projects and environments | Done | Branch, connection, target schema and threads per environment |
| Runs in Docker | Done | Clone, generated `profiles.yml`, concurrency limit, timeout, cancel, artifacts kept |
| Live logs | Done | SSE stream, ANSI colors, follow mode |
| App database | Done | SQLAlchemy + Alembic; tests run on SQLite and PostgreSQL in CI |
| Web UI | Done for milestone 1 | Runs, run detail, projects, connections, settings; light and dark |
| CI | Done | API tests on SQLite + Postgres, a real dbt run in Docker, web build, image builds |
| Codespaces setup (non-prod) | Written, untested on GitHub | Runs locally in the same way (Docker + SQLite) |
| VM deployment (prod) | Images build and start in CI | Not yet deployed to a real VM |
| Scheduling, GitHub, lineage, users | Planned | See the [roadmap](docs/roadmap.md) |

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
│   │   │   ├── api/              routes: connections, projects + environments, runs + logs
│   │   │   ├── connections/      adapter field specs, secret encryption, profiles.yml generation
│   │   │   ├── db/               SQLAlchemy models and sessions
│   │   │   ├── runs/             RunManager (queue, logs, cancel, timeout), git checkout
│   │   │   └── runner/           Runner protocol + DockerRunner
│   │   ├── migrations/           Alembic
│   │   └── tests/                pytest (unit, API, recovery, Docker runner, opt-in e2e)
│   └── web/                      React + Vite app
│       ├── src/pages/            Runs, RunDetail, Projects, Connections, Settings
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

Then add the sample warehouse as a connection, the repo itself as a project (`examples/jaffle-mini`), and run `dbt build`. Step by step: [docs/getting-started/codespaces.md](docs/getting-started/codespaces.md).

## Docs

Start at [docs/index.md](docs/index.md). Preview locally with `uvx --with mkdocs-material mkdocs serve`. Refresh the UI screenshots with `make screenshots` while the API runs with sample data (needs Chromium: `npx playwright install chromium`). Every change that alters the UI or the architecture updates the screenshots and the diagram in the same pull request.
