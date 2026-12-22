# Develop in Codespaces

1. On GitHub: **Code → Codespaces → Create codespace on main**.
2. `.devcontainer/` builds a Python 3.13 + Node 22 container with Docker-in-Docker and the GitHub CLI (`gh`, signed in as you), then runs `infrastructure/non-prod/scripts/post-create.sh`, which installs dependencies and starts the sample warehouse. The app database is a SQLite file, so there is no database service to run. If `make up` says Docker is missing, see [Docker is missing](#docker-is-missing).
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

**Quickest:** `make demo` loads all of the below (and people, more jobs, a notification channel and a run) through the API; then follow the [Demo](demo.md) tour. The steps here do it by hand.

The codespace has a sample warehouse (Postgres on `:5433`) and a tiny dbt project in `examples/jaffle-mini`. The dev API token is `dev-token` (set in `devcontainer.json`, and used by the web app automatically).

In the UI (port 5173), after creating the first admin (see [Sign in](#sign-in-and-api-tokens) below):

1. **Connections → New connection**: PostgreSQL, host `127.0.0.1`, port `5433`, user `warehouse`, password `warehouse-dev`, dbname `analytics`.
2. **Projects → New project**: name `jaffle-mini`, git URL `/workspaces/data-platform-dbtcore-ui` (local paths are allowed in dev only), subdirectory `examples/jaffle-mini`.
3. **Environment** on the project: name `qa`, branch `main`, the connection above, schema `jaffle_qa`.
4. **Runs → New run**: pick `jaffle-mini / qa`, command `build`. The log streams live; expect `PASS=12`.
5. **Jobs → New job**: name `nightly-qa`, environment `jaffle-mini / qa`, tasks `seed` (command `seed`) and `build` (command `build`, depends on `seed`), schedule **Every day at 06:00** in your time zone. **Run now** starts it at once; the schedule starts it every day.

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

Save it as a job with a schedule, and start the job by name (what CI would do):

```bash
curl -s localhost:8000/api/v1/jobs -H "$H" -H "Content-Type: application/json" \
  -d '{"name": "nightly-qa", "environment_id": "<environment id>", "tasks": [{"key": "seed", "command": ["seed"]}, {"key": "build", "command": ["build"], "depends_on": ["seed"]}], "schedule_cron": "0 6 * * *", "schedule_timezone": "UTC", "schedule_enabled": true}'
```

```bash
curl -s localhost:8000/api/v1/runs -H "$H" -H "Content-Type: application/json" \
  -d '{"project": "jaffle-mini", "job": "nightly-qa"}'
```

## Sign in and API tokens

The first time you open the UI it asks you to create the first admin. Give it the bootstrap token `dev-token` (from `DBTUI_API_TOKENS`), your name, an email and a password of 12 characters or more. Add more people under **Users**.

`dev-token` also works as an API token, with admin rights, as in the `curl` examples above. For anything else, create a named token in **Settings → API tokens** (or `POST /api/v1/tokens`): it gets at most your role, can be limited to one project, is shown once (only its hash is stored), and can be revoked there.

The first run pulls the dbt image (`ghcr.io/dbt-labs/dbt-postgres`), so it takes longer. Run containers use the host network in dev (`DBTUI_RUN_NETWORK=host`) so they can reach the warehouse on `127.0.0.1`.

## Edit in the Studio

Open **Studio** (developers and admins). Create a branch from `main`, pick the environment whose connection to use, and keep the suggested schema (`dbt_<you>`): your previews read from and compile into it, apart from everyone else's. Open a model, then **Compile** to see its SQL or **Preview** (Ctrl+Enter) for its first rows; the **Scratch query** takes any SQL with `ref()` and macros. A query may end with its own `LIMIT` (and a `;`): it is previewed as written, and without one the first 100 rows are shown. Ctrl+S saves. **Commit** (top left) shows the diff; **Commit and push** pushes your branch, then open a pull request. A preview of a model reads its parents from your schema, so build them there once (for the sample project: `dbt build` in the command line at the bottom). The command line takes dbt commands only, such as `dbt build -s my_model+` or `dbt test`; **Build** runs `dbt build -s` for the open model. Output streams in the **Terminal** tab as dbt prints it, and **Cancel** stops it.

To push from the Studio, the project's repository access needs write rights (see [GitHub](../infrastructure/github.md)). The sample project (a local path) accepts pushes to new branches.

## Private repositories and GitHub

A project can clone a private repository with a deploy key (generated on the Projects page), an access token, or the GitHub App, and jobs can run on pull requests and merges. Setup and the security notes: [GitHub](../infrastructure/github.md). To try triggers without exposing your codespace, replay a webhook delivery from GitHub, or post a signed payload to `/api/v1/github/webhook` yourself (see `apps/api/tests/test_github_webhooks.py` for the shape).

## Docker is missing

`make up` (and the setup script) first run `infrastructure/non-prod/scripts/check-docker.sh`. If it says **Docker is not installed here**, or you see `docker: command not found` (often with `gh: command not found` too), the codespace was not built from `.devcontainer/devcontainer.json`, which installs Docker. Usually the build failed and Codespaces opened a *recovery* container (a plain container without our tools) instead.

The log line that tells you why is usually the first error, for example `ENOENT ... .devcontainer/Dockerfile` (the config names a file that is not in the repository). CI now catches that one: `scripts/check_structure.py` fails when `devcontainer.json` names a missing Dockerfile. Edit `.devcontainer/devcontainer.json` by hand, and keep `"image"` unless you add the Dockerfile in the same commit.

1. Press Ctrl+Shift+P (Cmd+Shift+P on a Mac) and run **Codespaces: View Creation Log**. A line about recovery mode, or an error while installing a feature, confirms it.
2. Run **Codespaces: Full Rebuild Container**. It takes a few minutes; the setup script runs again at the end.
3. Check: `docker info` answers, and `make up` starts the warehouse.

If the rebuild fails again, the creation log says which step. To start clean, delete the codespace and create a new one on `main`.

If Docker is installed but **its daemon is not answering**, it is usually still starting (the check waits a minute). Otherwise run `sudo /usr/local/share/docker-init.sh`, or rebuild as above.

Without Docker you can still run `make api`, `make web`, `make test` and use the UI; dbt runs, Studio previews and the sample warehouse need it.

## Refresh the screenshots

With the API running and some runs in the list:

```bash
make screenshots
```

This writes `docs/images/ui-*-{light,dark}.png`. Commit them with any change to the UI.
