# 0004 SQLite in non-prod, PostgreSQL in prod

Status: accepted (2026-12-08)

**Context.** Codespaces should start fast with as few moving parts as possible. Prod runs on one VM where durability and concurrent writers (API, scheduler, run workers) matter.

**Decision.** The app database URL is configuration (`DBTUI_DATABASE_URL`). Non-prod defaults to a SQLite file; prod uses PostgreSQL. dbt runs use Docker in both, unchanged.

**Consequences.**

- Easier: no database container in Codespaces; reset by deleting a file.
- Harder: the two databases can behave differently. Rules to keep them in step: use SQLAlchemy with portable types, run migrations (Alembic) on both, and avoid Postgres-only features (JSONB operators, `SKIP LOCKED` queues, advisory locks). The run queue lives in the API process, with state persisted in the database.
- SQLite allows one writer at a time. Fine for a single developer; it is not a prod option.
- Before milestone 2 (scheduling), add a CI job that runs the API tests against Postgres as well as SQLite so drift is caught early.
