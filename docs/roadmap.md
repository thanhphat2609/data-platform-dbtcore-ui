# Roadmap

Rough order; each milestone should be usable on its own.

| # | Milestone | Done when |
|---|---|---|
| 0 | Bootstrap (done) | Repo, docs, Codespaces, prod compose, API/web skeletons, tests pass |
| 1 | Run a job end to end (done) | Connections with encrypted secrets; projects with environments (branch, connection, schema); checkout a repo; `DockerRunner` runs dbt with a generated `profiles.yml`; logs stream to the UI over SSE; cancel and timeout |
| 2 | Jobs and schedules (done) | Saved jobs (environment + steps), cron schedules with time zones, API tokens (create, revoke in the UI) |
| 3 | GitHub (next) | GitHub App; run on PR and merge; status checks on the PR |
| 4 | Lineage and artifacts | Parse `manifest.json` and `run_results.json`; lineage graph; test results |
| 5 | Production hardening | Users and roles, backups, notifications, rootless Docker or runner service |
| 6 | UI polish | Dark mode QA, keyboard navigation, command palette, empty and error states |
