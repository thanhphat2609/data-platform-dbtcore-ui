# Codemap

Keep this file current: search it before working in an unfamiliar area.

```
apps/api/
  app/main.py                  create_app(): settings, migrations, RunManager, routers, lifespan
  app/config.py                Settings from DBTUI_* environment variables
  app/auth.py                  Who is calling (bootstrap token, API token, session cookie + CSRF header); role check
  app/validation.py            Project names, git URLs, branches, subdirs, dbt command allowlist
  app/api/deps.py              Request-scoped DB session, settings, RunManager
  app/api/connections.py       /adapters, /connections (secrets write-only)
  app/api/projects.py          /projects (+ repository access, /check-access)
  app/api/environments.py      /projects/{id}/environments, /environments/{id}
  app/api/jobs.py              /jobs: tasks (DAG), parallelism, run_after (other jobs), cron, GitHub triggers, notifications
  app/api/job_schemas.py       TaskIn, JobIn, JobPatch, JobOut (with last run, notify_on, channel ids), job_out
  app/api/runs.py              /runs (job, or environment + tasks/steps), /runs/{id}, /cancel, /logs (SSE, ?task=)
  app/api/run_schemas.py       RunIn, RunOut (with per-task state), run_query
  app/api/lineage.py           /environments/{id}/lineage (+ /node?id=), /runs/{id}/results
  app/api/auth_routes.py       /auth: status, setup (first admin), login, logout, me, password; sign-in throttle
  app/api/users.py             /users (admins): add, role, disable, reset password; keeps one active admin
  app/api/audit.py             /audit (admins): newest first, filter by actor, action, target
  app/api/tokens.py            /tokens: create (token shown once), list, revoke
  app/api/studio.py            /studio/{project}: open or switch a branch, status, diff, discard, commit + push, pull, PR
  app/api/studio_files.py      /studio/{project}: files, file read/write/delete, move, compile, preview
  app/api/studio_terminal.py   /studio/{project}/commands: run, list, follow (SSE), cancel terminal commands
  app/api/studio_support.py    Studio route helpers: the person, project and workspace, dbt target; error mapping
  app/api/notifications.py     /notification-channels (admins): list, add, edit, delete, test; URLs write-only (host shown)
  app/api/ops.py               /metrics (Prometheus text); /ready lives in main.py (no token)
  app/api/github.py            /github (status) and /github/webhook (signed; no API token)
  app/artifacts/manifest.py    Manifest parsing (v10-v12): graph nodes, tests per node, columns, code
  app/artifacts/results.py     run_results.json parsing: status, timing, failures, message per node
  app/artifacts/store.py       RunArtifacts: a run's manifest and results (per task, else top level)
  app/artifacts/cache.py       FileCache: parses cached by path and mtime
  app/artifacts/lineage.py     Lineage of an environment, node details + history, run results
  app/artifacts/schemas.py     Response models for lineage, node details and results
  app/connections/model.py     Field and Adapter specs; value checks (types, choices, JSON/PEM keys), show_if, prune
  app/connections/catalog.py   The databases: postgres, mysql, sqlserver, snowflake, bigquery, redshift (fields, images)
  app/connections/tester.py    Test a connection: dbt debug --connection on a scratch project, through the Runner
  app/runner/hints.py          Plain-language hint for docker's "image not found" output
  app/connections/adapters.py  Re-exports model and catalog
  app/connections/secrets.py   SecretBox: Fernet encryption with DBTUI_SECRET_KEY
  app/connections/profiles.py  profiles.yml generation (secrets as env_var references)
  app/db/models/                SQLAlchemy models, re-exported by __init__: base (Base, UTCDateTime), projects
                               (Connection, Project, Environment), jobs (Job, JobDependency, Run, RunTask), users
                               (ApiToken, User, UserSession, AuditEvent), studio, notifications
  app/git/access.py            Repository access: deploy keys, tokens, App; git env (no argv secrets); URL parsing
  app/git/project_access.py    Setting a project's repository access (API side); GitHub repo of a project
  app/github/client.py         GitHubApp: app JWT (RS256), installation tokens (cached), check runs
  app/github/webhooks.py       Signature check; pull_request and push -> runs (forks and drafts skipped)
  app/github/checks.py         CheckReporter: mirrors GitHub-triggered runs to check runs (idempotent sync)
  app/db/session.py            Engine (SQLite pragmas), Alembic upgrade/downgrade, session factory
  app/jobs/schedule.py         Cron validation, time zones, next fire time (croniter)
  app/jobs/scheduler.py        Scheduler: polls due jobs, atomic claim, skips overlaps and missed ticks
  app/jobs/dag.py              Task validation (keys, cycles, retries), topological order, steps -> chain
  app/jobs/dependencies.py     Jobs that run after jobs: cycle check, DependencyTrigger listener (atomic claim)
  app/runs/manager.py          RunManager: queue, per-job serialization, cancel, logs, listeners, outcome
  app/runs/turns.py            JobTurns: runs of one job take turns (pull request runs apart)
  app/runs/logfile.py          follow_file: a log file's lines, then new ones while its writer is active
  app/runs/execution.py        prepare(): checkout + profiles.yml; run_container(): one dbt container
  app/runs/orchestrator.py     RunTasks: one run's tasks (retries, target/<task>, [task] log prefix, timeout)
  app/runs/dag_executor.py     execute_dag(): pure asyncio DAG executor (parallel, upstream_failed, stop)
  app/runs/tasks_store.py      run_tasks rows: create, update status/attempts, cancel unfinished
  app/runs/create.py           Run creation with tasks (shared by API, scheduler, webhooks, job dependencies)
  app/runs/checkout.py         Git: shallow clone of a branch or fetch of one commit; ls-remote branches
  app/users/passwords.py       scrypt hashing, password policy
  app/users/principal.py       Principal (who, role, project), roles
  app/users/policy.py          The role each route needs; routes a project-limited token may use
  app/users/sessions.py        Session cookies: start, look up, end (hashes only)
  app/users/audit.py           Audit events and the middleware that records every change
  app/studio/service.py        Studio: where working copies live, a lock per copy, git credentials per operation
  app/studio/repo.py           WorkingCopy: clone, switch, status, diff, discard, commit, push, pull (git subprocesses)
  app/studio/paths.py          Safe paths inside a working copy, file list, text read/write, move, delete
  app/studio/dbt.py            StudioDbt: compile/preview and streamed terminal commands via the Runner, own schema, deps first
  app/studio/commands.py       The terminal's command line: dbt arguments only, refused flags
  app/studio/terminal.py       Terminal: background commands, log files, cancel, restart recovery
  app/studio/events.py         Reads dbt --log-format json: compiled SQL, preview rows, errors
  app/runner/base.py           Runner protocol, RunSpec, RunResult, RunStatus
  app/runner/docker.py         DockerRunner + build_docker_command (pure, unit-tested); hardening flags
  app/notifications/message.py RunSummary: the text, Slack and webhook bodies of a finished run
  app/notifications/send.py    Sender: Slack/webhook POST (httpx, no redirects), email (SMTP); NotifyError
  app/notifications/notifier.py Notifier: RunManager listener, claims runs.notified_at once, never fails a run
  app/notifications/store.py   Outcomes, a job's channels (set, list)
  app/ops/metrics.py           Prometheus text: runs by status, per-job last result, duration, last success
  migrations/                  Alembic (render_as_batch for SQLite); 0004 = tasks, run_tasks, job_dependencies; 0005 = users; 0006 = studio workspaces; 0007 = studio commands; 0008 = notification channels, jobs.notify_on, runs.notified_at
  tests/conftest.py            FakeRunner, temp git repos, settings (SQLite or DBTUI_TEST_DATABASE_URL), GitHub fixtures
  tests/github_support.py      Fake GitHub (httpx.MockTransport), signed webhook delivery, helpers
  tests/test_jobs.py           Jobs, steps, scheduler ticks, API tokens, UTC timestamps
  tests/test_dag.py            Task validation and the DAG executor (no database)
  tests/test_orchestration.py  Parallel tasks, retries, cancel, job dependencies, per-job serialization
  tests/test_users.py          Setup, sign-in, CSRF, roles, users admin, password change, throttling
  tests/test_access.py         Token roles and owners, project-scoped tokens, audit log
  tests/test_studio.py         Studio: branches, files, path safety, roles, commit + push, pull, pull requests
  tests/test_studio_dbt.py     Studio compile and preview (FakeRunner), dbt JSON events
  tests/test_studio_terminal.py Studio terminal: parsing, commands, cancel, one at a time, privacy
  tests/test_docker_studio.py  Studio compile, preview and a terminal dbt build with real dbt (opt-in: pytest -m docker)
  tests/users_support.py       Sign in as a user in tests (explicit session cookies)
  tests/test_lineage.py        Lineage, node details and run results from real (trimmed) dbt artifacts
  tests/fixtures/              manifest.json and run_results.json from dbt 1.9 (jaffle-mini)
  tests/test_github_webhooks.py Webhooks (PRs, merges, forks), check runs against a fake GitHub
  tests/test_repo_access.py    Deploy keys, tokens, GitHub App access, check-access
  tests/test_notifications.py  Channels API, job notify settings, once-per-run sends (fake HTTP + SMTP)
  tests/test_ops.py            /ready without a token, /metrics content
  tests/test_migrations.py     Upgrade a database holding data, then downgrade
  tests/test_docker_runner.py  DockerRunner against a fake docker CLI
  tests/test_docker_e2e.py     Real dbt in Docker (opt-in: pytest -m docker)
apps/web/
  src/brand.ts                 PRODUCT_NAME (Strata): the UI's name, in one place
  src/nav.ts                   NAV: the pages and their menu groups (sidebar, g shortcuts, palette); NavIntent (open a form from the palette)
  src/theme.ts                 Light/dark/system theme: <html data-theme>, stored choice
  src/keyboard/                CommandPalette (Ctrl/Cmd+K), commands.ts (what it offers, matching), shortcuts.ts
                               (global keys), ShortcutHelp (? dialog), useIntent (a page acting on a palette intent)
  src/App.tsx                  Router and shell
  src/auth.tsx                 AuthProvider (sign-in gate), useAuth, <Can role> to hide actions
  src/api-studio.ts            Studio API + types
  src/logstream.ts             followEvents / followLogs: SSE logs of runs and terminal commands
  src/api-access.ts            Sign-in, users, tokens and audit API + types
  src/project.tsx              Selected project (localStorage); Runs, Jobs and Projects show only it
  src/api.ts                   Typed API client, token storage (types re-exported from types.ts)
  src/pages/ConnectionTest.tsx Test connection button and dbt's output
  src/pages/ConnectionForm.tsx Connection form: fields, choices, show_if and "More options" from /adapters
  src/types.ts                 Core API types: runs, jobs, tasks, projects, environments, connections
  src/api-notifications.ts     Notification channels API + types, outcomes
  src/types-lineage.ts         Types of the lineage and results API
  src/format.ts                Durations, relative times, steps parsing, schedule presets, trigger labels, GitHub links
  src/pages/                   RunsPage, RunDetailPage (task graph, steps with logs), JobsPage, LineagePage, ProjectsPage, ...
  src/pages/settings/          Account (password), Appearance (theme), Notifications (channels, test), ApiTokens (role, project), GitHubApp
  src/pages/SignInPage.tsx     Sign in, or create the first admin with a bootstrap token
  src/pages/UsersPage.tsx      Users (admins); AuditPage.tsx: audit log (admins)
  src/pages/StudioPage.tsx     Studio, the whole window: Git and files, editor, results, command line (loaded on demand)
  src/pages/studio/            BranchForm, FileTree, CodeEditor (CodeMirror), EditorBar, OutputPanel, ChangesPanel, BottomPanel (tabs), NoProject,
                               GitPane (branch, commit, pull), TerminalPanel (command line + output), useTerminal (its state)
  src/pages/lineage/           select.ts (dbt-like selectors), NodePanel (tests, columns, code, history, build)
  src/pages/runs/              RunMeta (facts), steps.ts (splits the log into steps), RunSteps (each with its log and time), RunResults (results table)
  src/pages/jobs/              JobForm, TaskEditor (tasks + live graph), JobCells (schedule, triggers), NotifyFields
  src/pages/projects/          NewProjectForm, RepoAccess, AccessFields, EnvironmentForm
  src/components/              Sidebar (grouped menu, folds to a rail), Brand (mark and name), LogView, StatusBadge, ResultBadge (dbt statuses), AnsiLine, DagGraph (tasks/jobs/lineage), ui.tsx
                               (Field, PageHeader, useLoad), states.tsx (Loading, Empty, ErrorBanner, NotFound,
                               describeError), Dialog (modal), ErrorBoundary (a page's crash stays in the page)
  src/styles/tokens.css        Design tokens (light + dark + run-status + log colors)
  src/styles/*.css             base, shell (menu, main area), steps, studio-panels, controls, content, features, orchestration, lineage, access, studio, keyboard, states: styles that consume the tokens
  scripts/screenshots.mjs      Captures docs/images/ui-*-{light,dark}.png (make screenshots); fails on misaligned form rows
  scripts/alignment.mjs        The form-row alignment check used by screenshots.mjs
  Caddyfile                    Serves the built SPA in the web image
scripts/check_structure.py     Line length (120) and file size limits (300 app / 400 tests), run in CI
scripts/render_prod_env.py    Deploy workflow: write the VM's .env from GitHub secrets and variables (tested in tests/test_deploy_env.py)
scripts/demo_data.py          make demo: sample people, connection, project, jobs, channel, a run (through the API)
examples/jaffle-mini/          Tiny dbt project (seeds, 3 models, 7 tests) for e2e and dev
infrastructure/
  non-prod/                    docker-compose (sample warehouse; app DB is SQLite), post-create script, check-docker.sh (make up)
  prod/                        docker-compose (Caddy, web, api, Postgres), Caddyfile, deploy scripts
  prod/scripts/backup.sh       pg_dump + run data archive + SHA256SUMS, prunes old; restore.sh checks and restores
  prod/scripts/release.sh      on the VM: build images for a commit, start, wait for ready, prune (run by the Deploy workflow)
  prod/scripts/vm-setup.sh     fresh VM: Docker, rsync, firewall, /opt/dbtui; github-secrets.sh sets the GitHub secrets from stdin
  prod/systemd/                dbtui-backup.service + .timer (daily)
.devcontainer/                 Codespaces definition
.github/workflows/             ci.yml (checks), deploy.yml (merge to main -> Azure VM over SSH, ADR 0014)
docs/images/                   UI screenshots (generated; do not edit by hand)
