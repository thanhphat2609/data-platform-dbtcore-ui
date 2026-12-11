import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .api import (
    audit,
    auth_routes,
    connections,
    environments,
    github,
    jobs,
    lineage,
    notifications,
    ops,
    projects,
    runs,
    studio,
    studio_files,
    studio_terminal,
    tokens,
    users,
)
from .api.auth_routes import Throttle
from .api.deps import new_id
from .auth import require_auth
from .config import Settings
from .config import settings as default_settings
from .connections.secrets import SecretBox
from .connections.tester import ConnectionTester
from .db.session import make_engine, migrate, session_factory
from .github.checks import CheckReporter
from .github.client import GitHubApp
from .jobs.dependencies import DependencyTrigger
from .jobs.scheduler import Scheduler
from .notifications.notifier import Notifier
from .notifications.send import Sender
from .runner.base import Runner
from .runner.docker import DockerOptions, DockerRunner
from .runs.manager import RunManager
from .studio.service import Studio
from .studio.terminal import Terminal
from .users.audit import audit_middleware


def _configure_logging() -> None:
    """Show the app's own INFO logs (runs, scheduler) next to uvicorn's."""
    logger = logging.getLogger("dbtui")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False


def create_app(
    settings: Settings | None = None,
    runner: Runner | None = None,
    scheduler: bool = True,
    github_app: GitHubApp | None = None,
    notify_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    st = settings or default_settings
    _configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # noqa: ANN202
        for path in (st.data_path, st.logs_path, st.artifacts_path, st.workspace_path):
            path.mkdir(parents=True, exist_ok=True)
        migrate(st.sqlalchemy_url)
        engine = make_engine(st.sqlalchemy_url)
        app.state.settings = st
        app.state.sessions = session_factory(engine)
        app.state.login_throttle = Throttle()
        # One runner per process: it tracks the runs it started.
        options = DockerOptions(
            cpus=st.run_cpus, memory=st.run_memory, network=st.run_network, hardened=st.run_hardened,
            pids=st.run_pids_limit,
        )  # fmt: skip
        run_with = runner or DockerRunner(options)
        app.state.github = github_app or GitHubApp(st)
        app.state.connection_tester = ConnectionTester(st, run_with)
        app.state.manager = RunManager(st, run_with, app.state.sessions, github=app.state.github)
        app.state.studio = Studio(st, run_with, github=app.state.github)
        app.state.terminal = Terminal(st.logs_path, app.state.sessions, app.state.studio.dbt, st.studio_timeout_seconds)
        app.state.terminal.recover_interrupted()
        app.state.notifier_sender = Sender(st, notify_transport)
        notifier = Notifier(app.state.sessions, SecretBox(st.secret_key), app.state.notifier_sender, st.public_url)
        app.state.notifier = notifier
        app.state.manager.add_listener(notifier.sync)
        app.state.manager.add_listener(DependencyTrigger(app.state.sessions, app.state.manager, new_id))
        if app.state.github.configured:
            app.state.manager.add_listener(CheckReporter(app.state.github, app.state.sessions, st.public_url).sync)
        # Close the GitHub checks of runs a restart interrupted.
        app.state.manager.notify(app.state.manager.recover_interrupted())
        app.state.scheduler = Scheduler(app.state.sessions, app.state.manager, poll_seconds=st.scheduler_poll_seconds)
        if scheduler and st.scheduler_enabled:
            app.state.scheduler.start()
        try:
            yield
        finally:
            await app.state.scheduler.stop()
            await app.state.terminal.shutdown()
            await app.state.manager.shutdown()
            engine.dispose()

    app = FastAPI(title="data-platform-dbtcore-ui API", version="0.8.0", lifespan=lifespan)
    app.middleware("http")(audit_middleware)

    @app.get("/api/v1/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/ready", tags=["health"])
    def ready() -> JSONResponse:
        """Ready to serve: the app database answers. For load balancers and container health checks."""
        try:
            with app.state.sessions() as s:
                s.execute(text("select 1"))
        except Exception:  # any database error means not ready
            return JSONResponse({"status": "database unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    routers = (connections, projects, environments, jobs, runs, lineage, notifications, ops)
    routers += (studio, studio_files, studio_terminal, tokens, users, audit)
    for module in routers:
        app.include_router(module.router, dependencies=[Depends(require_auth)])
    # Sign-in routes: status, setup and login are open; the others check the caller themselves.
    app.include_router(auth_routes.router)
    # Its status route takes a token; its webhook is verified by GitHub's signature instead.
    app.include_router(github.router)
    return app


app = create_app()
