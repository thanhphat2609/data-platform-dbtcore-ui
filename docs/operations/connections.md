# Connections and environments

Strata works the way dbt Cloud does: **you do not keep a `profiles.yml` in your repository.** You set up the
warehouse once in the UI, and every run gets a generated profile.

1. **Connection**: the warehouse and its credentials (Connections page). Secrets are encrypted at rest with
   `DBTUI_SECRET_KEY` and never returned by the API.
2. **Environment** (Projects page): a Git branch, the connection it writes with, a target schema (a dataset in
   BigQuery, a database in MySQL) and threads.
3. **Jobs**: created per environment. A run writes to that environment's connection and schema.

The repository only needs a `dbt_project.yml` with a `profile:` name. Strata writes a profile with that name for
the run and points dbt at it (`DBT_PROFILES_DIR`), which wins over any `profiles.yml` in the repository. Secrets
reach dbt as `env_var()` references, passed to the container by name, never in arguments, logs or files.

## Databases

![The new-connection form for SQL Server, showing the service principal fields](../images/ui-connection-form-light.png)

The form shows the fields of the database you choose, and changes with the sign-in method. Fields marked
*more options* are folded under "More options".

| Database | Fields | Sign-in methods |
|---|---|---|
| PostgreSQL | host, port (5432), database, user, password; more: SSL mode, connect timeout | password |
| Amazon Redshift | as PostgreSQL, port 5439 | password |
| Snowflake | account, user, warehouse, database, role (optional); more: query tag, keep session alive | password, or key pair (private key as PEM, optional passphrase) |
| Google BigQuery | project ID, service account key (paste the JSON), location (optional); more: query priority, billing project, cost limit, query timeout, retries | service account key |
| Microsoft SQL Server / Azure SQL | server, port (1433), database; more: encrypt, trust server certificate, login and query timeout | SQL login, Microsoft Entra ID user and password, Entra ID service principal (tenant, client ID, client secret) |
| MySQL / MariaDB | server, port (3306), user, password; more: character set, collation | password |

Values are checked when you save: a service account key must be a JSON object with `client_email` and
`private_key`; a Snowflake private key is stored as one base64 line; choices and numbers are validated. Changing
the sign-in method drops the secrets of the old one. Template markers (`{{ }}`) are rejected in any field.

## Images

PostgreSQL, Redshift, Snowflake and BigQuery run on the dbt Labs images. MySQL and SQL Server need images you
build: see [dbt images](../infrastructure/dbt-images.md).

## What is verified

The profile Strata writes for BigQuery, SQL Server (SQL login and service principal), MySQL and Snowflake
(password) was parsed by the real dbt adapters (`dbt parse`), and Snowflake key pairs load with dbt-snowflake's
own key loader. Strata has **not** been run against real warehouses of these types yet: try a connection with a
run of `dbt debug` in the Studio terminal first.
