# data-platform-dbtcore-ui

Self-hosted UI and API for dbt Core. FastAPI backend (`apps/api`), React + Vite frontend (`apps/web`), PostgreSQL, one Docker container per dbt run.

- Read `docs/architecture/codemap.md` before working in an unfamiliar area, and keep it updated when you add or move files.
- Execution of dbt goes only through the `Runner` protocol (`apps/api/app/runner/base.py`). Do not call Docker from routes.
- UI colors, spacing and fonts come from `apps/web/src/styles/tokens.css`. No hard-coded hex values in components. Status uses icon + text + color.
- Never put secrets in argv, logs or committed files. Warehouse credentials are passed to run containers by name (`-e NAME`).
- Commands: `make api`, `make web`, `make test`, `make up`.
- Non-prod = Codespaces (`.devcontainer`, `infrastructure/non-prod`). Prod = one VM (`infrastructure/prod`).
- Do not copy code from reference projects (see `docs/research/reference-projects.md`) without keeping their license notice.
