"""Settings, read from environment variables prefixed with ``DBTUI_``."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DBTUI_", env_file=".env", extra="ignore")

    # Comma-separated API tokens allowed to trigger runs. Empty = every request is rejected.
    api_tokens: str = ""
    # Which Runner implementation executes dbt: "docker" (default).
    runner: str = "docker"
    # Image used for dbt runs; pin the dbt version in the tag.
    dbt_image: str = "ghcr.io/dbt-labs/dbt-postgres:1.9.latest"
    # Host directory that holds project checkouts (mounted read-write into run containers).
    workspace_dir: str = "/var/lib/dbtui/workspaces"
    # App database. SQLite in non-prod (a file, no service to run); Postgres in prod.
    # Keep queries portable: no Postgres-only features (JSONB, SKIP LOCKED, ...).
    database_url: str = "sqlite:///./data/dbtui.db"
    # Max runs executing at once; further runs wait in the queue.
    max_concurrent_runs: int = 2

    @property
    def token_set(self) -> set[str]:
        return {t.strip() for t in self.api_tokens.split(",") if t.strip()}


settings = Settings()
