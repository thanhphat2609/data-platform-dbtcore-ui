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

Trigger a run through the API (the dev token is `dev-token`, set in `devcontainer.json`):

```bash
curl -X POST localhost:8000/api/v1/runs \
  -H "Authorization: Bearer dev-token" -H "Content-Type: application/json" \
  -d '{"project": "sample", "command": ["build"]}'
```

!!! note
    The skeleton starts the container but does not yet check out projects or store runs. See the [roadmap](../roadmap.md).
