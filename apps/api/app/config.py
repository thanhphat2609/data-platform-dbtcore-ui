"""Settings, read from environment variables prefixed with ``DBTUI_``."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DBTUI_", env_file=".env", extra="ignore")

    # Comma-separated bootstrap API tokens, with admin rights and no user: for creating the first
    # admin and for automation configured by environment. Empty = only users and UI-made tokens.
    api_tokens: str = ""

    # Where run logs, artifacts and (by default) the SQLite file and checkouts live.
    data_dir: str = "./data"
    # App database. Empty = SQLite file in data_dir (non-prod). Prod: postgresql://...
    # Keep queries portable: no Postgres-only features (JSONB, SKIP LOCKED, ...). See ADR 0004.
    database_url: str = ""
    # Per-run checkouts, mounted into run containers. Empty = data_dir/workspaces.
    # Must be the same path on the Docker host (prod mounts it at the same path).
    workspace_dir: str = ""

    # Override the dbt image per adapter, e.g. "postgres=registry/dbt-postgres:1.9.4".
    # Defaults are in app/connections/adapters.py. An image's entrypoint must be `dbt`.
    dbt_images: str = ""
    # Fernet key that encrypts connection secrets at rest. Generate once:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Losing it makes stored secrets unreadable; changing it requires re-entering them.
    secret_key: str = ""
    # Docker network for run containers, e.g. "host" in Codespaces. Empty = Docker default.
    run_network: str = ""
    # Names of environment variables passed through to run containers (by name, never by value
    # in argv), e.g. warehouse passwords that profiles.yml reads with env_var().
    run_env_passthrough: str = ""
    run_cpus: str = "1"
    run_memory: str = "2g"
    # Hardened run containers (read-only root, no capabilities); turn off only for images that must write outside
    # the project folder and /tmp.
    run_hardened: bool = True
    run_pids_limit: int = 512
    run_timeout_seconds: int = 3600
    # Max runs executing at once; further runs wait in the queue.
    max_concurrent_runs: int = 2
    # Studio compile and preview: how long one dbt command may take.
    studio_timeout_seconds: int = 300
    # Scheduler: polls for due jobs. Disable on extra API replicas if you ever run more than one
    # (claims are atomic, so leaving it on is safe, just redundant).
    scheduler_enabled: bool = True
    scheduler_poll_seconds: float = 30
    # GitHub App (optional): runs jobs on pull requests and merges, reports check runs, and
    # gives projects with "GitHub App" access a token to clone. See docs/infrastructure/github.md.
    github_app_id: str = ""
    # PEM text (newlines may be written as \n) or a path to the .pem file.
    github_app_private_key: str = ""
    github_app_private_key_file: str = ""
    # Secret set on the App's webhook; webhooks are refused until it is set.
    github_webhook_secret: str = ""
    # https://api.github.com, or https://HOST/api/v3 for GitHub Enterprise Server.
    github_api_url: str = "https://api.github.com"
    # Public address of this UI, for links from GitHub checks, e.g. https://dbt.example.com
    public_url: str = ""
    # Sign-in: how long a browser stays signed in, and whether the session cookie is HTTPS-only
    # ("auto": when public_url starts with https://).
    session_hours: int = 168
    cookie_secure: str = "auto"
    # Email notifications (optional): an SMTP server. security: starttls (port 587), tls (465) or none.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: str = "starttls"
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    # Allow projects whose git URL is a local path. Development only.
    allow_local_repos: bool = False

    @property
    def token_set(self) -> set[str]:
        return set(_csv(self.api_tokens))

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure.lower() in ("true", "1", "yes"):
            return True
        if self.cookie_secure.lower() in ("false", "0", "no"):
            return False
        return self.public_url.startswith("https://")

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).resolve()

    @property
    def workspace_path(self) -> Path:
        return Path(self.workspace_dir).resolve() if self.workspace_dir else self.data_path / "workspaces"

    @property
    def logs_path(self) -> Path:
        return self.data_path / "logs"

    @property
    def known_hosts_path(self) -> Path:
        return self.data_path / "ssh" / "known_hosts"

    @property
    def artifacts_path(self) -> Path:
        return self.data_path / "artifacts"

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url or f"sqlite:///{self.data_path / 'dbtui.db'}"
        # Plain postgresql:// means psycopg 3 here (SQLAlchemy would default to psycopg2).
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def passthrough_names(self) -> list[str]:
        return _csv(self.run_env_passthrough)

    @property
    def image_overrides(self) -> dict[str, str]:
        pairs = (item.split("=", 1) for item in _csv(self.dbt_images) if "=" in item)
        return {k.strip(): v.strip() for k, v in pairs}


settings = Settings()
