# Codemap

Keep this file current: search it before working in an unfamiliar area.

```
apps/api/
  app/main.py            FastAPI app and routes (/api/v1/health, /api/v1/runs)
  app/config.py          Settings from DBTUI_* environment variables (incl. database_url)
  app/auth.py            Bearer API-token dependency
  app/runner/base.py     Runner protocol, RunSpec, RunResult, RunStatus
  app/runner/docker.py   DockerRunner + build_docker_command (pure, unit-tested)
  tests/                 pytest
apps/web/
  src/App.tsx            App shell + runs table (mock data)
  src/styles/tokens.css  Design tokens (light + dark + run-status colors)
  src/styles/app.css     Component styles that consume the tokens
  scripts/screenshots.mjs  Captures docs/images/ui-runs-{light,dark}.png (make screenshots)
infrastructure/
  non-prod/              docker-compose (sample warehouse; app DB is SQLite), post-create script
  prod/                  docker-compose (Caddy, web, api, Postgres), Caddyfile, deploy scripts
.devcontainer/           Codespaces definition
docs/images/             UI screenshots (generated; do not edit by hand)
```
