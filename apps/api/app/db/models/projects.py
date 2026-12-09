"""Where dbt runs: warehouse connections, projects (git repositories) and their environments."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UTCDateTime, utcnow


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
