#!/usr/bin/env bash
# Build the dbt images that dbt-labs does not publish (MySQL, SQL Server). Used by `make dbt-images` and release.sh.
set -euo pipefail
cd "$(dirname "$0")"
docker build -t dbtui-dbt-mysql:1.7 mysql
docker build -t dbtui-dbt-sqlserver:1.12 sqlserver
