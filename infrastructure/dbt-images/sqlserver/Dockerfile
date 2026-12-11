# dbt for SQL Server / Azure SQL. dbt-labs publishes no image for it, and the adapter needs Microsoft's ODBC driver.
# Build: make dbt-images   (tag dbtui-dbt-sqlserver:1.12). The entrypoint must be `dbt`.
# ACCEPT_EULA=Y accepts Microsoft's licence for the ODBC driver: https://aka.ms/odbc18eula
FROM python:3.12-slim-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl gnupg ca-certificates \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft.gpg \
    && echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/microsoft.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
        > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc \
    && apt-get purge -y curl gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir "dbt-sqlserver~=1.12.0" \
    && useradd --create-home --uid 1000 dbt
USER dbt
WORKDIR /usr/app
ENTRYPOINT ["dbt"]
