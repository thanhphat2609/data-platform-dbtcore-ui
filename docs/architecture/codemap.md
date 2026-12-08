# Codemap

Keep this file current: search it before working in an unfamiliar area.

```
apps/api/
  app/main.py            FastAPI app and routes (/api/v1/health, /api/v1/runs)
  app/config.py          Settings from DBTUI_* environment variables
  app/auth.py            Bearer API-token dependency
  app/runner/base.py     Runner protocol, RunSpec, RunResult, RunStatus
  app/runner/docker.py   DockerRunner + build_docker_command (pure, unit-tested)
  tests/                 pytest
apps/web/
  src/App.tsx            App shell + runs table (mock data)
  src/styles/tokens.css  Design tokens (light + dark + run-status colors)
  src/styles/app.css     Component styles that consume the tokens
infrastructure/
  non-prod/              docker-compose (Postgres + sample warehouse), post-create script
  prod/                  docker-compose (Caddy, web, api, Postgres), Caddyfile, deploy scripts
.devcontainer/           Codespaces definition
```
