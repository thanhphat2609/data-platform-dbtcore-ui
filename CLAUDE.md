# data-platform-dbtcore-ui

Self-hosted UI and API for dbt Core. FastAPI backend (`apps/api`), React + Vite frontend (`apps/web`), SQLite (non-prod) / PostgreSQL (prod), one Docker container per dbt run.

- Read `docs/architecture/codemap.md` before working in an unfamiliar area, and keep it updated when you add or move files.
- Execution of dbt goes only through the `Runner` protocol (`apps/api/app/runner/base.py`), called only by `RunManager` (`app/runs/manager.py`) and, for Studio compile, preview and terminal commands, `StudioDbt` (`app/studio/dbt.py`). Do not call Docker from routes.
- Connections store secrets encrypted (`DBTUI_SECRET_KEY`); the API never returns them. Runs get a generated `profiles.yml` whose secrets are `env_var()` references. See ADR 0005.
- Endpoints that start background work (`POST /runs`) must be `async def`; do blocking DB work there with `asyncio.to_thread`.
- Create runs through `app/runs/create.py` (API, scheduler and GitHub webhooks share it). The scheduler (`app/jobs/scheduler.py`) claims due jobs with a conditional UPDATE; keep that pattern for anything that must fire once across processes (ADR 0006).
- Timestamp columns use `UTCDateTime` so SQLite returns aware UTC like Postgres. New migrations go in `migrations/versions/`; `tests/test_migrations.py` upgrades a database holding data.
- UI colors, spacing and fonts come from `apps/web/src/styles/tokens.css`. No hard-coded hex values in components. Status uses icon + text + color.
- Never put secrets in argv, logs or committed files. Warehouse credentials are passed to run containers by name (`-e NAME`). Git credentials go through `app/git/access.py` (`GIT_CONFIG_*` env or a 0600 key file outside mounted dirs, deleted after use). Reject Jinja in user-supplied profile fields.
- GitHub: the webhook (`app/api/github.py`) is the only route besides health and sign-in (`/auth/status`, `/auth/setup`, `/auth/login`) that takes no token or session; it must verify the signature first. Pull requests from forks never run (they would get warehouse credentials). Check runs are an idempotent sync from RunManager listeners (ADR 0007); GitHub failures must never fail a run. Tests use a fake GitHub (`httpx.MockTransport`) and `url.insteadOf` to clone a local repo as `https://github.com/...`.
- Code structure (CI checks it with `scripts/check_structure.py`, ruff and prettier): lines ≤ 120 characters, app files ≤ 300 lines, tests ≤ 400. Split by responsibility before a file grows past that; run `make format` and `make lint`.
- Runs execute tasks as a DAG: `app/runs/dag_executor.py` (pure asyncio) via `orchestrator.py`; jobs that run after jobs start from `app/jobs/dependencies.py` (conditional UPDATE claim on `deps_since`). See ADR 0008.
- Commands: `make api`, `make web`, `make test`, `make lint`, `make format`, `make up`, `make screenshots` (refresh `docs/images`; needs the API running with sample data).
- Tests: `make test` (SQLite). Also on Postgres with `DBTUI_TEST_DATABASE_URL`, and a real dbt run with `pytest -m docker` (see `tests/test_docker_e2e.py`).
- **Every change keeps the pictures current:** if it changes the UI, run `make screenshots` and commit `docs/images`; if it changes components, data flow or infrastructure, update the Mermaid diagram in `README.md` and `docs/architecture/overview.md` (they are the same diagram). Also update `README.md` "Where things stand" and the codemap.
- Lineage and run results are read from the kept dbt artifacts (`app/artifacts/`), not stored in the database; parse defensively (unknown fields, older manifests). See ADR 0009.
- Studio (ADR 0011): file paths go through `app/studio/paths.py` (`safe_path`: no `..`, no `.git`, no symlink out of the working copy). Git credentials reach the working copy only through `git_env`, never its remote URL. No Studio commits to branches environments deploy from. The terminal (ADR 0012) runs dbt arguments only (`app/studio/commands.py`, never a shell), one command per working copy (its dbt lock), visible only to its owner.
- Access: every route is checked by `app/auth.py` against the role table in `app/users/policy.py` (write routes are admin-only unless listed). Routes that read or run a project's things must respect project-limited tokens (`Principal.sees`/`check_project`). Changes are audited by a middleware; do not log secrets in audit details. See ADR 0010.
- Keep SQL portable between SQLite and Postgres (no JSONB, `SKIP LOCKED`, advisory locks). See ADR 0004.
- Non-prod = Codespaces (`.devcontainer`, `infrastructure/non-prod`). Prod = one VM (`infrastructure/prod`).
- Do not copy code from reference projects (see `docs/research/reference-projects.md`) without keeping their license notice.
