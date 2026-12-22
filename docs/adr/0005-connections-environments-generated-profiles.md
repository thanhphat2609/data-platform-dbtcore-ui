# 0005 Connections in the UI, environments per project, generated profiles.yml

Status: accepted (2026-12-08)

**Context.** dbt needs a `profiles.yml` with warehouse credentials. Teams run the same project against several targets (for example QA and prod), each from its own branch. We could ask users to commit or upload a `profiles.yml`, or manage connections in the app as dbt Cloud does.

**Decision.**

- **Connections** are created in the UI. Their fields come from a per-adapter spec (now `app/connections/catalog.py`, with the field types in `model.py`) that mirrors the dbt adapter's profile fields. Secret fields (passwords) are encrypted with Fernet using `DBTUI_SECRET_KEY` and are write-only: the API returns only which secrets are set.
- A **project** is a git repository plus an optional subdirectory. An **environment** belongs to a project and sets the branch, the connection, the target schema and threads. A run always targets one environment.
- For each run the API **generates `profiles.yml`**: the profile name comes from `dbt_project.yml`, the target is named after the environment, and each secret is written as `{{ env_var('DBTUI_SECRET_<FIELD>') }}`. The decrypted value is passed to the run container only as an environment variable (`-e NAME`), so it is never on disk, in argv or in logs.
- Non-secret fields and the target schema reject Jinja markers (`{{`, `{%`), so a connection cannot be made to read another environment variable such as a secret.

**Consequences.**

- Users never handle `profiles.yml`; the same project runs in QA and prod by picking an environment.
- `DBTUI_SECRET_KEY` must be backed up: without it, stored secrets cannot be decrypted and must be entered again. Changing it needs a re-encryption step (not built yet).
- Each new adapter needs a field spec. Adapters not in the list cannot be used until added.
- Anyone with an API token can start runs that use the stored credentials; per-user permissions come with users and roles (roadmap milestone 5).

**Update (milestone 11).** The list now covers PostgreSQL, MySQL, SQL Server, Snowflake, BigQuery and Redshift. Fields can depend on a choice (`show_if`: the SQL Server service principal asks for a tenant and client; Snowflake key pair for a private key), and a field that no longer applies is dropped on save. A JSON secret (BigQuery's key) reaches dbt as `{{ fromjson(env_var(...)) }}`. The rest of the decision stands. Per-user permissions arrived with users and roles (milestone 6, ADR 0010).
