#!/usr/bin/env bash
# Runs once when the Codespace is created.
set -euo pipefail
pip install --quiet uv
(cd apps/api && uv venv .venv && uv pip install --python .venv/bin/python -r pyproject.toml pytest pytest-asyncio httpx)
(cd apps/web && npm install --no-audit --no-fund)
# Sample warehouse only (the app database is SQLite). Without Docker, say how to fix it
# instead of failing the whole setup: the API, web app and tests work without it.
if bash infrastructure/non-prod/scripts/check-docker.sh; then
  docker compose -f infrastructure/non-prod/docker-compose.yml up -d
  echo "Ready. API: make api   |   Web: make web   |   Tests: make test"
else
  echo "Set up without Docker: dbt runs and the sample warehouse need it (see above)."
fi
