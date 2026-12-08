# Roadmap

Rough order; each milestone should be usable on its own.

| # | Milestone | Done when |
|---|---|---|
| 0 | Bootstrap (this) | Repo, docs, Codespaces, prod compose, API/web skeletons, tests pass |
| 1 | Run a job end to end | Database models (SQLite and Postgres) for projects, jobs, runs; checkout a repo; `DockerRunner` runs dbt; logs stream to the UI over SSE |
| 2 | Schedule and API | Cron jobs, queue with max concurrency, API tokens (create, revoke), trigger via API |
| 3 | GitHub | GitHub App; run on PR and merge; status checks on the PR |
| 4 | Lineage and artifacts | Parse `manifest.json` and `run_results.json`; lineage graph; test results |
| 5 | Production hardening | Users and roles, backups, notifications, rootless Docker or runner service |
| 6 | UI polish | Dark mode QA, keyboard navigation, command palette, empty and error states |
