# dbt images

Every run is one Docker container whose entrypoint is `dbt`. The image comes from the connection's database.

| Database | Image | Where it comes from |
|---|---|---|
| PostgreSQL, Redshift, Snowflake, BigQuery | `ghcr.io/dbt-labs/dbt-<adapter>:1.9.latest` | Published by dbt Labs |
| MySQL / MariaDB | `dbtui-dbt-mysql:1.7` | Built from `infrastructure/dbt-images/mysql` |
| SQL Server / Azure SQL | `dbtui-dbt-sqlserver:1.12` | Built from `infrastructure/dbt-images/sqlserver` (installs Microsoft's ODBC driver 18; building accepts its licence) |

Build the two local images on the machine that runs Docker for Strata:

```bash
make dbt-images
```

In production `infrastructure/prod/scripts/release.sh` builds them on every deploy (cached after the first), so
nothing else is needed. A run (or a connection test) on a database whose image is missing fails with Docker's
"Unable to find image" and then "pull access denied", and Strata adds a line saying to run `make dbt-images`. (The
first line alone is normal: Docker prints it before every first pull of an image, also one that works.)

CI builds both images on every pull request (the `dbt-images` check), loads each adapter and runs `dbt parse` on a
profile of the kind Strata writes, so a broken Dockerfile shows up before a deploy.

The MySQL adapter is a community one and supports dbt-core 1.7 only, so that image pins 1.7. To use other images
(a newer dbt, a private registry), set `DBTUI_DBT_IMAGES`, for example
`mysql=registry.example.com/dbt-mysql:1.7,postgres=registry.example.com/dbt-postgres:1.9.4`.
