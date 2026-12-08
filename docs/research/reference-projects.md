# Reference projects

Reviewed 2026-12-08 from READMEs, file layout and route lists. **We did not run every feature**; we started dbt UI's backend and frontend locally to confirm they work.

## data-diving/dbt-ui (closest match)

MIT. FastAPI backend, React + Vite frontend, docker-compose. About 26k lines.

| Area | What it does | Our take |
|---|---|---|
| Scheduler | Cron jobs, catch-up of missed runs, rerun, cancel, run logs, retention, failure notifications (Telegram or webhook), encrypted per-job credentials | Reference for the job and run data model |
| Trigger | `POST /jobs/{id}/trigger` behind HTTP Basic auth | We need API tokens instead |
| Execution | dbt as a subprocess inside the backend container | We use Docker per run |
| Git | PAT-based clone, stage, commit, push, branches via per-user worktrees | We add a GitHub App and PR runs |
| Docs | MkDocs Material with Getting started, Using, Scheduler, Admin tabs | Layout we borrowed |

## EricLamphere/wickd

MIT. Local-first desktop app (Tauri) with a FastAPI backend and React frontend; single user, macOS. Has an optional paid Pro tier. Not a server-side product, so not a base. Worth borrowing as ideas: interactive DAG with selectors, impact analysis, column profiling, unit-test views, package manager, command palette. Its docs use `architecture.md`, `codemap.md` and task-based `how-to/` pages, which we adopted.

## Others seen in search

- `z3z1ma/dbt-osmosis`: YAML management and a Streamlit workbench.
- `astronomer/astronomer-cosmos`: run dbt projects as Airflow DAGs.
- `dbt-labs/dbt-server`: a web API for dbt (last updated 2024).
- `elementary-data/elementary`: dbt observability.

## Design source

`nextlevelbuilder/ui-ux-pro-max-skill` (MIT): used to generate the starting design system; see [Design system](../design/design-system.md).
