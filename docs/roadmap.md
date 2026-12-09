# Roadmap

Rough order; each milestone should be usable on its own.

| # | Milestone | Done when |
|---|---|---|
| 0 | Bootstrap (done) | Repo, docs, Codespaces, prod compose, API/web skeletons, tests pass |
| 1 | Run a job end to end (done) | Connections with encrypted secrets; projects with environments (branch, connection, schema); checkout a repo; `DockerRunner` runs dbt with a generated `profiles.yml`; logs stream to the UI over SSE; cancel and timeout |
| 2 | Jobs and schedules (done) | Saved jobs (environment + steps), cron schedules with time zones, API tokens (create, revoke in the UI) |
| 3 | GitHub (done) | Private repos (deploy key, token, GitHub App); run on PR (own schema) and merge; check runs on the PR; project switcher |
| 4 | Lineage and artifacts (next) | Parse `manifest.json` and `run_results.json`; lineage graph; test results |
| 5 | Production hardening | Users and roles, backups, notifications, rootless Docker or runner service |
| 6 | UI polish | Dark mode QA, keyboard navigation, command palette, empty and error states |

Follow-ups noted along the way:

- Drop `*_pr_*` schemas when a pull request closes; "Re-run" from the GitHub check.
- Slim CI: `state:modified+` against the last production manifest (needs milestone 4 artifacts).
- Per-environment environment variables and dbt `--vars`; dbt version per project.
- Notifications on failure (email, Slack, webhook); API tokens limited to one project.
