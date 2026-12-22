# Demo in non-prod

A tour of everything the project does, on the sample warehouse and the sample dbt project, in a codespace or on your machine. It takes about ten minutes. To set up the codespace itself, see [Develop in Codespaces](codespaces.md). Prefer to watch first? [The demo on YouTube](https://youtu.be/WEbDoFucEMw) (6½ minutes) shows every feature running on a production VM, with runs in QA and in production.

## Start it

```bash
make up    # sample warehouse (Postgres on :5433)
```

If it says Docker is missing, see [Docker is missing](codespaces.md#docker-is-missing).

```bash
make api   # API on :8000, in its own terminal
```

```bash
make web   # UI on :5173, in its own terminal
```

```bash
make demo
```

`make demo` (`scripts/demo_data.py`) uses the API only, with the dev bootstrap token, and skips what already exists, so it is safe to run again. It creates:

| What | Name |
|---|---|
| People | `admin@example.com`, `developer@example.com`, `viewer@example.com` (password printed at the end; set `DEMO_PASSWORD` to choose it) |
| Connection | `warehouse-dev`: the sample warehouse |
| Project | `jaffle-mini`: `examples/jaffle-mini` in this checkout, environments `qa` (schema `jaffle_qa`) and `prod` (`jaffle_prod`) on the current branch |
| Notification channel | `data-alerts`: a webhook to a local port nobody listens on (set `DEMO_WEBHOOK_URL` to a real receiver) |
| Jobs | `load-seeds` (daily 06:00 UTC), `transform` (a five-task DAG that runs after `load-seeds`), `qa-build`; the first two report failures to `data-alerts` |
| A run | `load-seeds`, once; `transform` then starts on its own |

The first run pulls the dbt image, so it takes a minute or two.

## Tour

Open port 5173 and sign in as **admin@example.com**. Press **Ctrl+K** (⌘K on a Mac) at any time to jump to a page, run or edit a job, or open a recent run; **?** lists every shortcut, and `g` then a key goes to a page (`g j` for Jobs).

1. **Runs.** `load-seeds` and then `transform` (trigger *Upstream job*). Open `transform`: the task graph, then the steps: each shows its status and time and opens to its own log. **Full log** has every line. **Results** lists the models and tests.
2. **Jobs.** Open `transform`: tasks with dependencies, retries and parallelism, *Run after jobs* `load-seeds`, and the **Notifications** section. **Run now** starts it; `load-seeds` shows its schedule and next run.
3. **Connections.** `warehouse-dev` shows its fields with the password as *set*, never its value. **Test connection** runs `dbt debug` with the stored credentials. **New connection** shows how the form changes with the database (try SQL Server and its sign-in methods).
4. **Lineage.** The models, seeds and tests of `jaffle-mini / prod` from the last run's artifacts. Click a model for its SQL, columns, tests and latest results.
5. **Studio.** Create a branch from the current one, environment `qa`, schema `dbt_ana`. In the command line at the bottom type `dbt build`, then open a model and **Preview** it (Ctrl+Enter). Edit, Ctrl+S, and **Commit 1 change** (top left) shows the diff.
6. **Settings → Notifications.** **Test** on `data-alerts` shows the error a broken channel gives. Point a channel at a receiver you control (a Slack incoming webhook, or a request bin) and **Test** again.
7. **Users** and **Audit log.** The three people and their roles; every change `make demo` made, by whom.
8. **Settings → Appearance.** Light, dark or follow the system.
9. **Settings → API tokens.** Create a viewer token limited to `jaffle-mini`: what CI or a Prometheus scraper would use.

Then sign in as **viewer@example.com** (read only: no Run or Edit buttons, no Studio) and **developer@example.com** (can run and edit jobs and use the Studio, cannot manage connections or users).

## From the command line

```bash
export H="Authorization: Bearer dev-token"
```

```bash
curl -s localhost:8000/api/v1/runs -H "$H" -H "Content-Type: application/json" -d '{"project": "jaffle-mini", "job": "qa-build"}'
```

```bash
curl -s localhost:8000/api/v1/metrics -H "$H"
```

```bash
curl -s localhost:8000/api/v1/ready
```

The first starts a job by name (what CI or Airflow would do), the second shows the Prometheus metrics, the third the readiness check. All routes: `localhost:8000/docs`.

## Make a run fail

To see a failure end to end (red status, failed task, notification attempt in the API log, `dbtui_job_last_run_failed` at 1): in the Studio, break a model's SQL, commit it to a branch, point the `qa` environment at that branch in **Projects**, add `data-alerts` to `qa-build`'s notifications, and run `qa-build`. Point `qa` back afterwards.

## Start again

Stop the API, delete `apps/api/data/` (the SQLite database, logs and working copies), start it, and run `make demo`.

For running it for real, see [Run in production](../operations/production.md).
