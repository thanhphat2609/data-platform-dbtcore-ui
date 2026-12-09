# Roadmap

Rough order; each milestone should be usable on its own.

| # | Milestone | Done when |
|---|---|---|
| 0 | Bootstrap (done) | Repo, docs, Codespaces, prod compose, API/web skeletons, tests pass |
| 1 | Run a job end to end (done) | Connections with encrypted secrets; projects with environments (branch, connection, schema); checkout a repo; `DockerRunner` runs dbt with a generated `profiles.yml`; logs stream to the UI over SSE; cancel and timeout |
| 2 | Jobs and schedules (done) | Saved jobs (environment + steps), cron schedules with time zones, API tokens (create, revoke in the UI) |
| 3 | GitHub (done) | Private repos (deploy key, token, GitHub App); run on PR (own schema) and merge; check runs on the PR; project switcher |
| 4 | Orchestration and code structure (done) | Jobs are task DAGs (parallel tasks, retries, `upstream_failed`); jobs run after other jobs; one run per job at a time; task graph and per-task logs in the UI; line and file size limits, ruff and prettier in CI |
| 5 | Lineage and test results (done) | Parse `manifest.json` and `run_results.json`; model lineage graph with latest results and tests; node details (columns, code, history); results and timings per run; dbt selectors and build from the graph |
| 6 | Users and roles (done) | Sign-in, roles (viewer, developer, admin), API tokens limited to a project, audit of who ran what |
| 7 | Studio: editor (done) | Browse and edit the project's files on a branch in the browser, commit and push, open a pull request; compile and preview a model |
| 8 | Studio: dbt terminal (done) | A dbt-only terminal per user in an isolated container (its own branch checkout, dev schema, no host access) |
| 9 | Production hardening (done) | Hardened run containers (read-only root, no capabilities, process limits); Slack, webhook and email notifications per job; readiness check and Prometheus metrics; backup and restore scripts with a daily timer; production and demo guides |
| 10 | UI polish (next) | Keyboard navigation, command palette, empty and error states |

The Studio needs users first: each developer gets their own branch, schema and container.

Follow-ups noted along the way:

- Drop `*_pr_*` schemas when a pull request closes; "Re-run" from the GitHub check.
- Slim CI: `state:modified+` against the last production manifest (the artifacts are now read; the comparison is not wired yet).
- Lineage: column-level lineage, a scheduled `dbt parse` so lineage follows the branch tip, model run-time trends stored in the database.
- Orchestration: re-run only failed tasks; task timeouts; sensors (wait for a source's freshness); cross-project job dependencies.
- Per-environment environment variables and dbt `--vars`; dbt version per project.
- Notifications: retries for a channel that is down, message templates, Microsoft Teams cards, per-project channels.
- Operations: rootless Docker or a runner service apart from the API (no Docker socket in the API container); retention for run logs, artifacts and old runs; off-site backup copies built in; OpenTelemetry traces.
- Studio: resolve merge conflicts and bring the base branch in from the browser; per-person warehouse credentials; remove working copies (and Studio command history) of people who left; a long-lived dbt process for faster compiles; a full shell or VS Code in the browser once containers are hardened.
- Web: update react-router (an advisory affects the version in use; its fix is a major version).
- Access: sign-in with SSO (OIDC), roles per project for people, password reset by email, audit log retention and export.
