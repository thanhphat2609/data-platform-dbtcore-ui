"""Upgrading a database that already holds data, and downgrading again.

Runs on its own database (a SQLite file, or a fresh Postgres database named by
DBTUI_TEST_MIGRATIONS_DATABASE_URL), never the shared test database.
"""

import json
import os

from sqlalchemy import create_engine, inspect, text

from app.db.session import downgrade, migrate


def test_0002_upgrade_keeps_milestone_1_runs(tmp_path):
    url = os.environ.get("DBTUI_TEST_MIGRATIONS_DATABASE_URL") or f"sqlite:///{tmp_path / 'm.db'}"
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    migrate(url, "0001")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(
            text("INSERT INTO connections VALUES ('c1','wh','postgres','{}','', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)")
        )
        c.execute(text("INSERT INTO projects VALUES ('p1','shop','https://example.com/r.git','', CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO environments VALUES ('e1','p1','qa','main','c1','s',4, CURRENT_TIMESTAMP)"))
        c.execute(
            text(
                "INSERT INTO runs (id, environment_id, command, status, trigger, git_branch, created_at) "
                "VALUES ('r1','e1','[\"build\"]','success','api','main', CURRENT_TIMESTAMP)"
            )
        )
    try:
        migrate(url)
        with engine.connect() as c:
            row = c.execute(text("SELECT command, steps, job_id, status FROM runs WHERE id = 'r1'")).one()
            assert row.steps is None and row.job_id is None and row.status == "success"
        tables = set(inspect(engine).get_table_names())
        assert {"jobs", "api_tokens"} <= tables

        downgrade(url, "0001")
        assert "jobs" not in set(inspect(engine).get_table_names())
        with engine.connect() as c:
            assert c.execute(text("SELECT count(*) FROM runs")).scalar() == 1
    finally:
        downgrade(url, "base")
        engine.dispose()


def test_0004_turns_job_steps_into_a_task_chain(tmp_path):
    url = os.environ.get("DBTUI_TEST_MIGRATIONS_DATABASE_URL") or f"sqlite:///{tmp_path / 'm.db'}"
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    migrate(url, "0003")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(
            text("INSERT INTO connections VALUES ('c1','wh','postgres','{}','', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)")
        )
        c.execute(
            text(
                "INSERT INTO projects (id, name, git_url, subdir, created_at) "
                "VALUES ('p1','shop','https://example.com/r.git','', CURRENT_TIMESTAMP)"
            )
        )
        c.execute(text("INSERT INTO environments VALUES ('e1','p1','qa','main','c1','s',4, CURRENT_TIMESTAMP)"))
        c.execute(
            text(
                "INSERT INTO jobs (id, project_id, environment_id, name, steps, schedule_timezone, schedule_enabled,"
                " created_at, updated_at) VALUES ('j1','p1','e1','nightly','[[\"seed\"],[\"build\",\"-s\",\"x\"]]',"
                " 'UTC', false, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        )
    try:
        migrate(url)
        with engine.connect() as c:
            row = c.execute(text("SELECT tasks, max_parallel, deps_since FROM jobs WHERE id = 'j1'")).one()
        tasks = json.loads(row.tasks) if isinstance(row.tasks, str) else row.tasks
        assert [(t["key"], t["command"], t["depends_on"]) for t in tasks] == [
            ("seed", ["seed"], []),
            ("build", ["build", "-s", "x"], ["seed"]),
        ]
        assert row.max_parallel == 2 and row.deps_since is not None
        assert {"run_tasks", "job_dependencies"} <= set(inspect(engine).get_table_names())
        downgrade(url, "0003")
        assert "run_tasks" not in set(inspect(engine).get_table_names())
    finally:
        downgrade(url, "base")
        engine.dispose()


def test_0005_keeps_existing_tokens_working_as_admin(tmp_path):
    url = os.environ.get("DBTUI_TEST_MIGRATIONS_DATABASE_URL") or f"sqlite:///{tmp_path / 'm.db'}"
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    migrate(url, "0004")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO api_tokens (id, name, token_hash, prefix, created_at) "
                "VALUES ('t1','airflow','abc','dbtui_x', CURRENT_TIMESTAMP)"
            )
        )
    try:
        migrate(url)
        with engine.connect() as c:
            row = c.execute(text("SELECT role, user_id, project_id FROM api_tokens WHERE id = 't1'")).one()
        assert (row.role, row.user_id, row.project_id) == ("admin", None, None)
        assert {"users", "user_sessions", "audit_events"} <= set(inspect(engine).get_table_names())
        downgrade(url, "0004")
        assert "users" not in set(inspect(engine).get_table_names())
        with engine.connect() as c:
            assert c.execute(text("SELECT count(*) FROM api_tokens")).scalar() == 1
    finally:
        downgrade(url, "base")
        engine.dispose()
