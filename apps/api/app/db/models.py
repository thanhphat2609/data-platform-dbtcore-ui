"""App tables. Portable between SQLite and PostgreSQL: plain types only (ADR 0004).

Connection   warehouse credentials, created in the UI (secrets encrypted)
Project      a git repository + the folder that holds dbt_project.yml
Environment  a project's deploy target (e.g. qa, prod): branch + connection + schema
Job          saved dbt steps for one environment, optionally on a cron schedule
Run          one execution of dbt steps in one environment (from a job or ad hoc)
ApiToken     an API token created in the UI (only its SHA-256 hash is stored)
"""

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC datetimes on every database.

    PostgreSQL keeps the offset; SQLite does not, and would hand back naive values that
    clients then read as local time. Store UTC, and always return aware UTC.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:  # noqa: ANN001
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(UTC)
        return value

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:  # noqa: ANN001
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    pass


class Connection(Base):
    __tablename__ = "connections"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    adapter: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict] = mapped_column(JSON)  # non-secret fields only
    secrets_encrypted: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    git_url: Mapped[str] = mapped_column(String(500))
    subdir: Mapped[str] = mapped_column(String(300), default="")  # "" = repository root
    # How runs reach the repository: "none" (public), "deploy_key" (SSH key we generate),
    # "token" (HTTPS token) or "github_app" (installation token of the configured GitHub App).
    git_auth: Mapped[str] = mapped_column(String(20), default="none")
    git_secret_encrypted: Mapped[str] = mapped_column(Text, default="")  # SecretBox; never returned
    git_public_key: Mapped[str] = mapped_column(Text, default="")  # deploy key, to add to the repo
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Environment(Base):
    __tablename__ = "environments"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(64))  # also the dbt target name
    git_branch: Mapped[str] = mapped_column(String(200))
    connection_id: Mapped[str] = mapped_column(ForeignKey("connections.id"), index=True)
    target_schema: Mapped[str] = mapped_column(String(200))
    threads: Mapped[int] = mapped_column(Integer, default=4)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    steps: Mapped[list[list[str]]] = mapped_column(JSON)  # dbt commands, run in order
    schedule_cron: Mapped[str | None] = mapped_column(String(100), nullable=True)
    schedule_timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # GitHub App triggers: on pull requests into the environment's branch, and on pushes to it.
    run_on_pull_request: Mapped[bool] = mapped_column(Boolean, default=False)
    run_on_merge: Mapped[bool] = mapped_column(Boolean, default=False)
    # When the scheduler should next start it; NULL when not scheduled. Claimed atomically.
    next_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id"), nullable=True, index=True)
    command: Mapped[list[str]] = mapped_column(JSON)  # the first step (kept for older clients)
    steps: Mapped[list[list[str]] | None] = mapped_column(JSON, nullable=True)  # NULL on runs before 0002
    status: Mapped[str] = mapped_column(String(20), index=True)
    # "api", "ui", "schedule", "pull_request" or "merge"
    trigger: Mapped[str] = mapped_column(String(20))
    git_branch: Mapped[str] = mapped_column(String(200))  # as configured when the run started
    git_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)  # what was checked out
    # GitHub-triggered runs check out this commit (not the branch tip) ...
    requested_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pull_request: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # ... pull request runs build into their own schema ...
    target_schema: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # ... and report to a check run on the commit.
    github_repo: Mapped[str | None] = mapped_column(String(200), nullable=True)  # owner/name
    github_check_run_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class ApiToken(Base):
    __tablename__ = "api_tokens"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 hex of the token
    prefix: Mapped[str] = mapped_column(String(16))  # first characters, to recognise it in the list
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
