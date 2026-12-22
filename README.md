# data-platform-dbtcore-ui

**Strata**: self-hosted web UI and API for dbt Core: edit models in the browser, run and schedule jobs, trigger them via API, monitor runs and logs, explore lineage, and connect GitHub.

> **Status: milestone 11 done.** Connections to PostgreSQL, MySQL, SQL Server, Snowflake, BigQuery and Redshift (with a test button), projects with environments and private-repository access, jobs as task DAGs with schedules and job dependencies, GitHub pull request and merge triggers with checks, dbt runs in Docker with live logs, model lineage with test results, users with roles, project-scoped API tokens and an audit log, the Studio (edit on your own branch, compile and preview, a dbt terminal, commit, pull request), production operations (hardened run containers, Slack, webhook and email notifications, Prometheus metrics, backups and restore), a keyboard-first UI (command palette, shortcuts, light and dark themes, clear loading, empty and error states) and a deploy to an Azure VM on every merge to `main` work end to end. Proposed next: SSO, a separate runner, slim CI; see the [roadmap](docs/roadmap.md).

Not affiliated with dbt Labs. dbt and dbt Core are trademarks of dbt Labs, Inc.

**Watch the demo (6½ minutes):** [Strata on YouTube](https://youtu.be/WEbDoFucEMw). It starts from an empty server and goes through a connection per environment, a project, the same `dbt build` in QA and in production (with the log lines that show which connection and schema each run used), lineage in both, a scheduled job, the Studio, notifications, people and the audit log.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-runs-dark.png">
  <img alt="Runs dashboard: KPIs and run history with status, environment, commit and duration" src="docs/images/ui-runs-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-studio-dark.png">
  <img alt="Studio: the project's files, a model open in the editor on the branch dev/screenshots, and the preview of its rows from the developer's own schema" src="docs/images/ui-studio-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-studio-terminal-dark.png">
  <img alt="Studio terminal: dbt build -s customers run on the branch dev/screenshots into the schema dbt_admin, finished with success, and dbt's streamed output" src="docs/images/ui-studio-terminal-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-palette-dark.png">
  <img alt="Command palette (Ctrl+K) searching for run: the Runs page, Run job commands for each job, New run, and recent runs with their status" src="docs/images/ui-palette-light.png">
</picture>

| Jobs: dependencies, schedules, triggers | Run: task graph and logs | Settings: notifications, GitHub, API tokens |
|---|---|---|
| ![Jobs: graph of jobs that run after each other, task counts, schedules, last run](docs/images/ui-jobs-light.png) | ![Run detail: facts, a 5-task graph with each task's status, started by its upstream job, and the steps with their status and time](docs/images/ui-run-detail-light.png) | ![Settings: notification channels, GitHub webhook status and URL, API tokens](docs/images/ui-settings-light.png) |

| Lineage: latest result and tests per model | Projects: repository access and environments | Connections (secrets encrypted) |
|---|---|---|
| ![Lineage: models and seeds with their latest status and test counts, a failing test, and a model's tests, columns and compiled SQL](docs/images/ui-lineage-light.png) | ![Projects with public and deploy-key access, check access result, environments](docs/images/ui-projects-light.png) | ![Connections with the password shown as set, never its value](docs/images/ui-connections-light.png) |

| Users and roles | Audit log: who did what | Sign in |
|---|---|---|
| ![Users: an admin, a developer and a viewer, with role, last sign-in and status](docs/images/ui-users-light.png) | ![Audit log: sign-ins, users created, a run started and a token created, with who did each](docs/images/ui-audit-light.png) | ![Sign-in page](docs/images/ui-signin-light.png) |

## What it does

- **Studio**: edit a project's files in the browser on your own branch (a new one, or an existing feature branch), with a code editor for SQL and YAML. **Compile** a model to see its SQL, or **preview** its first rows, from your own schema (`dbt_<you>`); a scratch query takes `ref()` and macros too. The **command line** at the bottom of the window runs dbt commands (`dbt build -s my_model+`, tests, seeds) on your branch and schema, in a container of their own, with live output and cancel; dbt only, never a shell. Review the diff, discard, **commit and push** as yourself, pull, and open a **pull request** (through the GitHub App, or GitHub's own form). Branches that environments deploy from are read-only here.
- **Connections**: like dbt Cloud, you enter the warehouse once in the UI (no `profiles.yml` in your repository); an environment points at a connection and jobs run per environment. PostgreSQL, MySQL, SQL Server, Snowflake, BigQuery and Redshift, each showing the fields it needs and its sign-in methods (SQL login, Entra ID, key pair, OAuth, service account key...). **Test connection** runs `dbt debug` with the stored credentials. Secrets are encrypted at rest and never returned by the API. See [Connections](docs/operations/connections.md).
- **Projects and environments**: a project is a git repository (and optional subdirectory), public or private: a deploy key generated for you, an access token, or the GitHub App. Each environment (for example `qa`, `prod`) picks a branch, a connection, a target schema and threads. Pick a project in the sidebar to see only its runs, jobs and settings.
- **Jobs**: a graph of dbt tasks for one environment, like Airflow tasks: each task is one dbt command that runs after the tasks it depends on, with retries; independent tasks run in parallel. Run a job now, from CI by name, on a cron schedule in any time zone, on pull requests, on merges, or **after other jobs** (it starts once all of them have succeeded).
- **GitHub**: pull requests into an environment's branch run in a schema of their own (`<schema>_pr_<number>`) on the exact commit, and report a check on the pull request (with the GitHub App). Merges run the deploy job. Pull requests from forks never run. Setup: [docs/infrastructure/github.md](docs/infrastructure/github.md).
- **Runs**: each task runs in its own Docker container, in one checkout; a failed task skips only the tasks after it. The run page shows the task graph and the steps: each step has its status and time and opens to its own log. `dbt deps` runs first when the project has packages.
- **Users and roles**: people sign in with email and password. **Viewers** see everything; **developers** also run, cancel and edit jobs and use the Studio; **admins** also manage connections, projects, users and the audit log. The first admin is created in the UI with a bootstrap token.
- **API tokens**: create them in Settings for CI, Airflow and scripts. A token has at most its owner's role and can be limited to one project (it then sees and runs only that project's jobs). Only a hash is stored; revoke any time.
- **Audit log**: every change made through the UI or API, and every sign-in, with who did it. Each run shows who started it.
- **Lineage**: the models, seeds, snapshots and sources of an environment and how they depend on each other, from its latest dbt artifacts. Each node shows its latest result and how many of its tests pass. Narrow it with dbt-like selectors (`+customers`, `stg_orders+`, `tag:daily`), then build the selection. Select a model for its tests, columns, source and compiled SQL, and recent results; build it alone or with its upstream.
- **Monitor**: live logs over SSE, cancel, timeouts, run history with KPIs; `run_results.json` and `manifest.json` are kept per run and per task, and a finished run lists every model and test with its status, time and message.
- **Notifications**: Slack (incoming webhook), any webhook (JSON) or email (SMTP) channels, set up by admins and tested from the UI. Each job picks the outcomes (failed, success, cancelled) and the channels; each finished run is reported once, with its failed tasks and a link. Channel URLs are encrypted.
- **Operations**: run containers with a read-only root, no Linux capabilities and process, CPU and memory limits; `/api/v1/ready` and Prometheus metrics (`/api/v1/metrics`: runs by status, each job's last result, duration and last success); `backup.sh` and `restore.sh` with a daily systemd timer. Guide: [Run in production](docs/operations/production.md).
- **Keyboard and states**: **Ctrl/Cmd+K** opens a command palette to jump to any page, run or edit a job, switch project or open a recent run; `g` then a key goes to a page (`g j` Jobs), `?` lists every shortcut. Light, dark or system theme (Settings → Appearance). Every page shows the same loading, empty (with the next step to take) and error states (plain words, **Try again**); a crashing page does not take the app down.
- **Planned**: SSO, a runner apart from the API, log retention. See the [roadmap](docs/roadmap.md).

## Architecture

```mermaid
flowchart LR
  user([Browser]) --> caddy["Caddy<br/>HTTPS and routing<br/>(prod only)"]
  ci(["CI, Airflow, scripts"]) -->|"POST /api/v1/runs<br/>Bearer API token"| caddy
  gh([GitHub]) -->|"webhooks: pull_request, push<br/>signed with the webhook secret"| caddy
  actions(["GitHub Actions<br/>Deploy after CI passes on main"]) -.->|"SSH: copy sources, build images on the VM,<br/>start the stack, check /ready"| caddy
  prom(["Prometheus"]) -->|"GET /api/v1/metrics<br/>Bearer API token"| caddy
  caddy --> web["web<br/>React + Vite"]
  caddy --> api["api<br/>FastAPI"]
  api --> studio["Studio<br/>a git working copy per person,<br/>files, commit + push, pull requests"]
  studio -->|"clone, push<br/>(credentials by env)"| repo
  studio -->|"compile, preview, terminal<br/>own dev schema"| runner
  api --> ctest["Test connection<br/>dbt debug on a scratch project"]
  ctest --> runner
  api --> authz["Sign-in and roles<br/>session cookies, API tokens,<br/>one role table, audit log"]
  api --> db[("App database<br/>connections and repo credentials (encrypted),<br/>projects, environments, jobs + task DAGs,<br/>runs + task state, users, session and token hashes,<br/>audit log, Studio branches, notification channels<br/>SQLite: dev · PostgreSQL: prod")]
  api --> hooks["GitHub webhooks<br/>PR and merge triggers<br/>forks skipped"]
  hooks -->|"PR / merge runs"| mgr
  sched["Scheduler<br/>cron per job, atomic claim"] -->|"due jobs"| mgr
  deps["Job dependencies<br/>run after other jobs,<br/>atomic claim"] -->|"downstream jobs"| mgr
  mgr -.->|"run succeeded"| deps
  api --> mgr["RunManager<br/>queue, concurrency limit,<br/>one run per job at a time"]
  mgr --> dag["Task DAG executor<br/>parallel tasks, retries,<br/>upstream_failed, timeout, cancel"]
  mgr -->|"1. git clone branch or commit<br/>deploy key, token or GitHub App"| repo[("Your dbt repo")]
  dag -->|"2. profiles.yml<br/>secrets as env_var()"| runner{{"Runner interface"}}
  runner --> docker["DockerRunner<br/>one container per task,<br/>read-only root, no capabilities,<br/>secrets passed as -e NAME"]
  docker -->|"3. dbt deps, seed, build..."| wh[("Your warehouse")]
  mgr -.->|"check runs (GitHub App)"| gh
  mgr -.->|"finished runs"| notify["Notifications<br/>per job: outcomes and channels,<br/>sent once per run"]
  notify --> chans(["Slack, webhooks, email"])
  backup["backup.sh, daily<br/>pg_dump + run data"] -.-> db
  dag -->|"4. manifest.json, run_results.json"| arts[("Artifacts<br/>per run and task")]
  arts --> lin["Lineage and results<br/>latest manifest per environment,<br/>newest result per node"]
  api --> lin
```

In production, merging to `main` deploys: the Deploy workflow writes the VM's `.env` from GitHub secrets, copies the sources over SSH and builds the images on the VM ([ADR 0014](docs/adr/0014-deploy-over-ssh-from-github-actions.md)).

Every API call except the webhook and health comes from a signed-in browser (session cookie) or an API token, and must have the role its route needs ([ADR 0010](docs/adr/0010-users-roles-and-audit.md)); changes go to the audit log. A run comes from the UI, the API, the scheduler, or a signed GitHub webhook (pull request or merge). It takes an environment, fetches its branch (or the exact commit GitHub sent) with the project's repository access, writes a `profiles.yml` whose secrets are `{{ env_var('DBTUI_SECRET_...') }}` references, and runs its tasks as a DAG, each in its own container. The decrypted secrets reach only that container's environment. Logs go to a file per run and stream to the UI. In the Studio, each developer has their own clone of the project on the server; compile and preview start a dbt container through the same Runner, with their own schema ([ADR 0011](docs/adr/0011-studio-working-copies.md)). In non-prod (Codespaces) there is no Caddy: the browser talks to Vite, which proxies `/api` to FastAPI. More in [docs/architecture](docs/architecture/overview.md).

## Stack

FastAPI (Python) · React + TypeScript + Vite · SQLite (non-prod) / PostgreSQL (prod) · Docker · Caddy. Why: [ADR 0002](docs/adr/0002-stack.md), [ADR 0004](docs/adr/0004-sqlite-non-prod-postgres-prod.md).

## Where things stand

| Area | State | Notes |
|---|---|---|
| Connections (PostgreSQL, MySQL, SQL Server, Snowflake, BigQuery, Redshift) | Done | Like dbt Cloud: connection → environment → jobs, no `profiles.yml` in the repo. The form shows each database's own fields and sign-in methods; secrets Fernet-encrypted (`DBTUI_SECRET_KEY`), never returned. A **Test connection** button runs `dbt debug`. Snowflake: password, key pair, OAuth, access token. BigQuery: service account, OAuth, machine credentials. Profiles verified with the real adapters' `dbt parse`, not against live warehouses (the OAuth methods never against an account). MySQL and SQL Server images are built in CI ([dbt images](docs/infrastructure/dbt-images.md)). See [Connections](docs/operations/connections.md) |
| Projects and environments | Done | Branch, connection, target schema and threads per environment; project switcher |
| Private repositories | Done | Deploy key (generated), access token or GitHub App; credentials encrypted, never in argv; check access |
| GitHub triggers and checks | Done | PR runs on the head commit in a PR schema, merge runs, forks skipped, check runs via the App. Tested against a fake GitHub; not yet against a real App |
| Runs in Docker | Done | Clone, generated `profiles.yml`, auto `dbt deps`, concurrency limit, timeout, cancel, artifacts per task; read-only root, no capabilities, no privilege gain, process limit |
| Orchestration | Done | Task DAGs per job (parallel, retries, upstream_failed), jobs that run after jobs, one run per job at a time. Tested with real dbt in Docker |
| Jobs and schedules | Done | Cron in any time zone; skips overlaps and missed ticks |
| Users, roles and audit | Done | Email + password (scrypt), HttpOnly session cookies with a CSRF header, viewer/developer/admin from one policy table, sign-in throttling, audit log of every change |
| API tokens | Done | Owned by a user, capped at the owner's role, optionally limited to one project; SHA-256 hashes only; last-used time |
| Live logs | Done | SSE stream, ANSI colors, follow mode |
| App database | Done | SQLAlchemy + Alembic; tests run on SQLite and PostgreSQL in CI |
| Model lineage and test results | Done | From each run's `manifest.json` and `run_results.json` (dbt 1.5+ artifacts); selectors, node details, build from the graph. Tested with real dbt in Docker |
| Studio | Done | Working copy per person and project, file tree and CodeMirror editor, compile and preview (model or scratch query) in the developer's schema, a dbt-only terminal (background commands, live output, cancel, history), diff, discard, commit and push, pull, pull requests via the GitHub App or a compare link. Tested with real dbt in Docker; pull requests against a fake GitHub |
| Notifications | Done | Slack, webhook and email channels; per-job outcomes and channels; once per run (conditional UPDATE claim); failures logged, never fail a run. Tested against fake HTTP and SMTP servers |
| Monitoring | Done | `/api/v1/ready` (compose health check), Prometheus text metrics; example alerts in the production guide |
| Backups | Done | `pg_dump` + run data archive with checksums, daily systemd timer, pruning, checked restore. Round trip tested on the prod compose stack; copying off the VM is up to you |
| Web UI | Done for milestone 11 | Sign-in, runs, run detail (task graph, steps with their own log and time, results table), jobs (task editor with graph preview, job dependencies, notifications), lineage, Studio, projects, connections, users, audit log, settings (appearance, notification channels, GitHub, API tokens); command palette and shortcuts; shared loading, empty and error states; actions hidden by role; light, dark or system theme |
| Code structure | Enforced in CI | Lines ≤ 120 characters, app files ≤ 300 lines, tests ≤ 400 (`scripts/check_structure.py`); ruff and prettier |
| CI | Done | API tests on SQLite + Postgres, migrations with data, a real dbt run in Docker, web build, image builds, the MySQL and SQL Server dbt images (built and `dbt parse`d) |
| Codespaces setup (non-prod) | Written, untested on GitHub | Runs locally in the same way (Docker + SQLite) |
| VM deployment (prod) | Written; first real deploy pending | The Deploy workflow (merge to `main` → Azure VM over SSH, images built on the VM, readiness checked through the public name; off until `PROD_DEPLOY_ENABLED`) and `github-secrets.sh` are tested with stand-ins and linted (actionlint), not yet run against a real VM. Setup: [Deploy from GitHub](docs/infrastructure/deploy.md) |
| SSO, separate runner | Planned | See the [roadmap](docs/roadmap.md) |

## Repository layout

```
.
├── apps/
│   ├── api/                      FastAPI service
│   │   ├── app/
│   │   │   ├── main.py           app factory: migrations, RunManager, routers
│   │   │   ├── config.py         DBTUI_* settings
│   │   │   ├── auth.py           who is calling (token or session cookie), role check
│   │   │   ├── validation.py     names, git URLs, branches, dbt command allowlist
│   │   │   ├── api/              routes: connections, projects + environments, jobs, runs + logs, lineage, studio, tokens, auth, users, audit, notifications, metrics, github
│   │   │   ├── artifacts/        dbt manifest + run results parsing, lineage and node details
│   │   │   ├── connections/      adapter field specs, secret encryption, profiles.yml generation
│   │   │   ├── db/               SQLAlchemy models (models/: one module per area, UTC timestamps) and sessions
│   │   │   ├── git/              repository access: deploy keys, tokens, git environment
│   │   │   ├── github/           GitHub App client, webhooks (PR + merge triggers), check runs
│   │   │   ├── jobs/             cron schedules, the scheduler, task DAG validation, job dependencies
│   │   │   ├── notifications/    run messages, Slack/webhook/email senders, the once-per-run notifier
│   │   │   ├── ops/              Prometheus metrics
│   │   │   ├── runs/             RunManager, task DAG executor, checkout + profiles, run creation
│   │   │   ├── runner/           Runner protocol + DockerRunner
│   │   │   ├── studio/           working copies (git), safe file paths, compile + preview, terminal commands, dbt JSON events
│   │   │   └── users/            passwords, sessions, roles policy, audit log
│   │   ├── migrations/           Alembic
│   │   └── tests/                pytest (unit, API, jobs + scheduler, orchestration, lineage, users + access, Studio, notifications, metrics, GitHub, migrations, opt-in e2e)
│   └── web/                      React + Vite app
│       ├── src/pages/            Runs, RunDetail (+ runs/), Jobs (+ jobs/), Lineage (+ lineage/), Studio (+ studio/), Projects, Connections, Users, Audit, Settings (+ settings/), SignIn
│       ├── src/auth.tsx          signed-in user, role checks (Can), sign-in gate
│       ├── src/keyboard/         command palette (Ctrl/Cmd+K), shortcuts (g + key, ?), palette commands
│       ├── src/nav.ts, theme.ts  the pages (grouped menu, shortcuts, palette); light/dark/system theme
│       ├── src/project.tsx       selected project (sidebar switcher)
│       ├── src/components/       StatusBadge, ResultBadge, AnsiLine, DagGraph, Dialog, ErrorBoundary, loading/empty/error states
│       ├── src/styles/           design tokens (tokens.css) and component styles
│       └── scripts/              screenshots.mjs (make screenshots)
├── examples/jaffle-mini/         tiny dbt project used by the e2e test and the dev setup
├── infrastructure/
│   ├── non-prod/                 Codespaces/dev: sample warehouse (Docker); app DB is SQLite
│   └── prod/                     one VM: Caddy + web + api + Postgres, deploy, backup and restore scripts, systemd timer
├── .devcontainer/                Codespaces definition (Docker-in-Docker)
├── docs/                         MkDocs site: getting started + demo, architecture, infrastructure, operations, design, ADRs, roadmap
├── .github/                      CI workflow, PR template, CODEOWNERS
├── scripts/                      check_structure.py (line and file size limits, CI), demo_data.py (make demo)
├── Makefile                      api, web, test, lint, format, up, down, demo, screenshots
├── mkdocs.yml
└── CLAUDE.md                     guidance for AI coding assistants
```

## Quick start (Codespaces)

Open a codespace on `main`. Then:

```bash
make api   # terminal 1: FastAPI on :8000, SQLite database file
```

```bash
make web   # terminal 2: Vite on :5173
```

```bash
make test
```

```bash
make demo  # sample warehouse, project, jobs, people, a notification channel and a run
```

Open the UI and sign in as `admin@example.com` with the password `make demo` printed, then follow the [demo tour](docs/getting-started/demo.md). To set it up by hand instead: [docs/getting-started/codespaces.md](docs/getting-started/codespaces.md). To run it for real: [Deploy on a VM](docs/infrastructure/prod-vm.md), then [Run in production](docs/operations/production.md).

## Docs

Start at [docs/index.md](docs/index.md): what it does, the [demo](docs/getting-started/demo.md), [running it in production](docs/operations/production.md), the architecture. Preview locally with `uvx --with mkdocs-material mkdocs serve`. Refresh the UI screenshots with `make screenshots` while the API runs with sample data, with an admin's `DBTUI_UI_EMAIL` and `DBTUI_UI_PASSWORD` in the environment (needs Chromium: `npx playwright install chromium`). Every change that alters the UI or the architecture updates the screenshots and the diagram in the same pull request.
