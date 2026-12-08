# Develop in Codespaces

1. On GitHub: **Code → Codespaces → Create codespace on main**.
2. `.devcontainer/` builds a Python 3.13 + Node 22 container with Docker-in-Docker, then runs `infrastructure/non-prod/scripts/post-create.sh`, which installs dependencies and starts the sample warehouse. The app database is a SQLite file, so there is no database service to run.
3. In two terminals:

```bash
make api   # FastAPI on :8000 (reload)
```

```bash
make web   # Vite on :5173 (proxies /api to :8000)
```

4. Check it works:

```bash
curl localhost:8000/api/v1/health
make test
```

## Run the sample project

The codespace has a sample warehouse (Postgres on `:5433`) and a tiny dbt project in `examples/jaffle-mini`. The dev API token is `dev-token` (set in `devcontainer.json`, and used by the web app automatically).

In the UI (port 5173):

1. **Connections → New connection**: PostgreSQL, host `127.0.0.1`, port `5433`, user `warehouse`, password `warehouse-dev`, dbname `analytics`.
2. **Projects → New project**: name `jaffle-mini`, git URL `/workspaces/data-platform-dbtcore-ui` (local paths are allowed in dev only), subdirectory `examples/jaffle-mini`.
3. **Environment** on the project: name `qa`, branch `main`, the connection above, schema `jaffle_qa`.
4. **Runs → Run job**: pick `jaffle-mini / qa`, command `build`. The log streams live; expect `PASS=12`.

Or the same with the API:

```bash
export H="Authorization: Bearer dev-token"
```

```bash
curl -s localhost:8000/api/v1/connections -H "$H" -H "Content-Type: application/json" \
  -d '{"name": "warehouse-dev", "adapter": "postgres", "values": {"host": "127.0.0.1", "port": 5433, "user": "warehouse", "password": "warehouse-dev", "dbname": "analytics"}}'
```

```bash
curl -s localhost:8000/api/v1/projects -H "$H" -H "Content-Type: application/json" \
  -d '{"name": "jaffle-mini", "git_url": "/workspaces/data-platform-dbtcore-ui", "subdir": "examples/jaffle-mini"}'
```

```bash
curl -s localhost:8000/api/v1/projects/<project id>/environments -H "$H" -H "Content-Type: application/json" \
  -d '{"name": "qa", "git_branch": "main", "connection_id": "<connection id>", "target_schema": "jaffle_qa"}'
```

```bash
curl -s localhost:8000/api/v1/runs -H "$H" -H "Content-Type: application/json" \
  -d '{"project": "jaffle-mini", "environment": "qa", "command": ["build"]}'
```

```bash
curl -N localhost:8000/api/v1/runs/<run id>/logs -H "$H"
```

The first run pulls the dbt image (`ghcr.io/dbt-labs/dbt-postgres`), so it takes longer. Run containers use the host network in dev (`DBTUI_RUN_NETWORK=host`) so they can reach the warehouse on `127.0.0.1`.

## Refresh the screenshots

With the API running and some runs in the list:

```bash
make screenshots
```

This writes `docs/images/ui-*-{light,dark}.png`. Commit them with any change to the UI.
