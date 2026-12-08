#!/usr/bin/env bash
# Runs once when the Codespace is created.
set -euo pipefail
pip install --quiet uv
(cd apps/api && uv venv .venv && uv pip install --python .venv/bin/python -r pyproject.toml pytest pytest-asyncio httpx)
(cd apps/web && npm install --no-audit --no-fund)
docker compose -f infrastructure/non-prod/docker-compose.yml up -d   # sample warehouse only; app DB is SQLite
echo "Ready. API: make api   |   Web: make web   |   Tests: make test"
