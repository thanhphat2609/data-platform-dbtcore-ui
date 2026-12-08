# data-platform-dbtcore-ui

Self-hosted web UI and API for dbt Core: run and schedule jobs, trigger them via API, monitor runs and logs, explore lineage, and connect GitHub.

> **Status: bootstrap.** The API and web app are skeletons and the UI below shows mock data. Nothing here runs real dbt jobs end to end yet; see the [roadmap](docs/roadmap.md).

Not affiliated with dbt Labs. dbt and dbt Core are trademarks of dbt Labs, Inc.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-runs-dark.png">
  <img alt="Runs dashboard (skeleton with mock data)" src="docs/images/ui-runs-light.png">
</picture>

## What it will do

- **Run and schedule** dbt jobs from the UI, with run history
- **Trigger via API** with tokens, for CI, Airflow and scripts
- **Monitor** runs: live logs, test results, failure notifications
- **Explore lineage** in an interactive graph
- **Connect GitHub**: run on PRs and merges
- **Isolated runs**: one Docker container per run

## Architecture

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

In non-prod (Codespaces) there is no Caddy: the browser talks to Vite, which proxies `/api` to FastAPI. More in [docs/architecture](docs/architecture/overview.md).

## Stack

FastAPI (Python) · React + TypeScript + Vite · SQLite (non-prod) / PostgreSQL (prod) · Docker · Caddy. Why: [ADR 0002](docs/adr/0002-stack.md), [ADR 0004](docs/adr/0004-sqlite-non-prod-postgres-prod.md).

## Where things stand

| Area | State | Notes |
|---|---|---|
| API: health, trigger a run, token auth | Skeleton | `POST /api/v1/runs` starts a container; run state is in memory |
| `Runner` interface + `DockerRunner` | Skeleton | Command building is tested; no real container started yet |
| App database | Not started | `DBTUI_DATABASE_URL` setting exists; no models or migrations |
| Web UI | Skeleton | Runs dashboard with mock data, light and dark |
| Codespaces setup (non-prod) | Written, untested | `.devcontainer` not yet built on GitHub |
| VM deployment (prod) | Written, untested | Compose files validate; images never built or deployed |
| Scheduling, GitHub, lineage, users | Planned | See the [roadmap](docs/roadmap.md) |

## Repository layout

```
.
├── apps/
│   ├── api/                    FastAPI service
│   │   ├── app/
│   │   │   ├── main.py         routes: /api/v1/health, /api/v1/runs
│   │   │   ├── config.py       DBTUI_* settings (database_url, api_tokens, ...)
│   │   │   ├── auth.py         Bearer API-token check
│   │   │   └── runner/         Runner protocol + DockerRunner
│   │   └── tests/              pytest
│   └── web/                    React + Vite app
│       ├── src/                app shell, design tokens (styles/tokens.css)
│       └── scripts/            screenshots.mjs
├── infrastructure/
│   ├── non-prod/               Codespaces/dev: sample warehouse (Docker); app DB is SQLite
│   └── prod/                   one VM: Caddy + web + api + Postgres, deploy scripts
├── .devcontainer/              Codespaces definition (Docker-in-Docker)
├── docs/                       MkDocs site: architecture, infrastructure, design, ADRs, research, roadmap
├── .github/                    CI workflow, CODEOWNERS
├── Makefile                    api, web, test, up, down, screenshots
├── mkdocs.yml
└── CLAUDE.md                   guidance for AI coding assistants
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

Details: [docs/getting-started/codespaces.md](docs/getting-started/codespaces.md).

## Docs

Start at [docs/index.md](docs/index.md). Preview locally with `uvx --with mkdocs-material mkdocs serve`. Refresh the UI screenshots with `make screenshots` (needs Chromium: `npx playwright install chromium`).
