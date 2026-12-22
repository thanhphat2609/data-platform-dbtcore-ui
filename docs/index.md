# data-platform-dbtcore-ui

**Strata**: self-hosted web UI and API for dbt Core: edit models in the browser, run and schedule jobs, trigger them via API or GitHub, monitor runs and logs, explore lineage, and get told when a job fails. One VM in production, a codespace for development.

**Status:** milestone 11 done. See the [roadmap](roadmap.md). **Demo video:** [watch it on YouTube](https://youtu.be/YbWpdeyfV6M) (3½ minutes).

## What it does

| Area | What you get |
|---|---|
| Connections | Like dbt Cloud: set up the warehouse in the UI (PostgreSQL, MySQL, SQL Server, Snowflake, BigQuery, Redshift), point an environment at it, create jobs per environment; no `profiles.yml` in the repo; a Test connection button |
| Studio | Edit a project on your own branch, compile and preview models in your own schema, a dbt terminal, commit, push, pull request |
| Jobs | dbt tasks as a graph (parallel, retries), cron schedules in any time zone, runs after other jobs, on pull requests and merges, from CI by name |
| Runs | One hardened Docker container per task, live logs, cancel, timeouts, model and test results |
| Lineage | Models, sources and tests from the last run's artifacts, with their latest results; build a selection |
| GitHub | Private repositories (deploy key, token or GitHub App), pull request runs in their own schema with checks |
| People | Email sign-in, viewer / developer / admin, project-limited API tokens, audit log |
| Operations | Slack, webhook and email notifications, Prometheus metrics, readiness check, backups and restore |
| UI | Command palette (Ctrl/Cmd+K), keyboard shortcuts (`?`), light/dark/system theme, clear loading, empty and error states |

## I want to…

| | Read |
|---|---|
| See it working, with sample data | [Demo in non-prod](getting-started/demo.md) |
| Start developing | [Develop in Codespaces](getting-started/codespaces.md) |
| Set up connections (BigQuery, Snowflake, SQL Server...) | [Connections and environments](operations/connections.md), [dbt images](infrastructure/dbt-images.md) |
| Deploy it on every merge (Azure VM, GitHub secrets) | [Deploy from GitHub](infrastructure/deploy.md) |
| Deploy it by hand | [Deploy on a VM](infrastructure/prod-vm.md) |
| Run it in production: people, alerts, monitoring, backups, upgrades | [Run in production](operations/production.md) |
| Connect GitHub, private repos | [GitHub](infrastructure/github.md) |
| Understand how it fits together | [Architecture overview](architecture/overview.md), [Codemap](architecture/codemap.md) |
| Change the look | [Design system](design/design-system.md) |
| Know why we chose X | [Decisions](adr/README.md) |
