# data-platform-dbtcore-ui

Self-hosted web UI and API for dbt Core: run and schedule jobs, trigger them via API, monitor runs and logs, explore lineage, and connect GitHub.

> **Status: bootstrap.** The API and web app are skeletons. Nothing here runs real dbt jobs end to end yet; see the [roadmap](docs/roadmap.md).

Not affiliated with dbt Labs. dbt and dbt Core are trademarks of dbt Labs, Inc.

## What it will do

- **Run and schedule** dbt jobs from the UI, with run history
- **Trigger via API** with tokens, for CI, Airflow and scripts
- **Monitor** runs: live logs, test results, failure notifications
- **Explore lineage** in an interactive graph
- **Connect GitHub**: run on PRs and merges
- **Isolated runs**: one Docker container per run

## Stack

FastAPI (Python) · React + TypeScript + Vite · PostgreSQL · Docker · Caddy. Why: [ADR 0002](docs/adr/0002-stack.md).

## Quick start (Codespaces)

Open a codespace on `main`. Then:

```bash
make api   # terminal 1
make web   # terminal 2
make test
```

Details: [docs/getting-started/codespaces.md](docs/getting-started/codespaces.md).

## Repository layout

| Path | Contents |
|---|---|
| `apps/api` | FastAPI app, `Runner` interface and `DockerRunner` |
| `apps/web` | React app and design tokens |
| `infrastructure/non-prod` | Codespaces/dev backing services |
| `infrastructure/prod` | VM deployment (Docker Compose + Caddy) |
| `.devcontainer` | Codespaces definition |
| `docs` | Architecture, infrastructure, design, decisions, research, roadmap (`mkdocs.yml`) |

## Docs

Start at [docs/index.md](docs/index.md). Preview locally with `uvx --with mkdocs-material mkdocs serve`.
