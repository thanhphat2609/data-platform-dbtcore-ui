# dbt for MySQL / MariaDB. dbt-labs publishes no image for it, and the community adapter supports dbt-core 1.7 only.
# Build: make dbt-images   (tag dbtui-dbt-mysql:1.7). The entrypoint must be `dbt`.
FROM python:3.11-slim-bookworm
RUN pip install --no-cache-dir "dbt-core~=1.7.0" "dbt-mysql~=1.7.0" \
    && useradd --create-home --uid 1000 dbt
USER dbt
WORKDIR /usr/app
ENTRYPOINT ["dbt"]
