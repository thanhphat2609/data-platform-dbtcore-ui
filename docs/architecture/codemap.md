# Codemap

Keep this file current: search it before working in an unfamiliar area.

```
apps/api/
  app/main.py                  create_app(): settings, migrations, RunManager, routers, lifespan
  app/config.py                Settings from DBTUI_* environment variables
  app/auth.py                  Bearer API-token dependency
  app/validation.py            Project names, git URLs, branches, subdirs, dbt command allowlist
  app/api/deps.py              Request-scoped DB session, settings, RunManager
  app/api/connections.py       /adapters, /connections (secrets write-only)
  app/api/projects.py          /projects, /projects/{id}/environments, /environments/{id}
  app/api/runs.py              /runs, /runs/{id}, /runs/{id}/cancel, /runs/{id}/logs (SSE)
  app/connections/adapters.py  Adapter field specs (postgres, redshift, snowflake), default images
  app/connections/secrets.py   SecretBox: Fernet encryption with DBTUI_SECRET_KEY
  app/connections/profiles.py  profiles.yml generation (secrets as env_var references)
  app/db/models.py             Connection, Project, Environment, Run
  app/db/session.py            Engine (SQLite pragmas), Alembic upgrade, session factory
  app/runs/manager.py          RunManager: queue, clone, profiles, timeout, cancel, logs, artifacts
  app/runs/checkout.py         Shallow git clone of one branch
  app/runner/base.py           Runner protocol, RunSpec, RunResult, RunStatus
  app/runner/docker.py         DockerRunner + build_docker_command (pure, unit-tested)
  migrations/                  Alembic (render_as_batch for SQLite)
  tests/conftest.py            FakeRunner, temp git repos, settings (SQLite or DBTUI_TEST_DATABASE_URL)
  tests/test_docker_runner.py  DockerRunner against a fake docker CLI
  tests/test_docker_e2e.py     Real dbt in Docker (opt-in: pytest -m docker)
apps/web/
  src/App.tsx                  Router and shell (sidebar nav)
  src/api.ts                   Typed API client, token storage, SSE log reader
  src/format.ts                Durations and relative times
  src/pages/                   RunsPage, RunDetailPage, ProjectsPage, ConnectionsPage, SettingsPage
  src/components/              StatusBadge, AnsiLine (ANSI colors via tokens), ui.tsx (shared bits)
  src/styles/tokens.css        Design tokens (light + dark + run-status + log colors)
  src/styles/app.css           Component styles that consume the tokens
  scripts/screenshots.mjs      Captures docs/images/ui-*-{light,dark}.png (make screenshots)
  Caddyfile                    Serves the built SPA in the web image
examples/jaffle-mini/          Tiny dbt project (seeds, 3 models, 7 tests) for e2e and dev
infrastructure/
  non-prod/                    docker-compose (sample warehouse; app DB is SQLite), post-create script
  prod/                        docker-compose (Caddy, web, api, Postgres), Caddyfile, deploy scripts
.devcontainer/                 Codespaces definition
docs/images/                   UI screenshots (generated; do not edit by hand)
