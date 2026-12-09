import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from .api import connections, jobs, projects, runs, tokens
from .auth import require_token
from .config import Settings, settings as default_settings
from .db.session import make_engine, migrate, session_factory
from .jobs.scheduler import Scheduler
from .runner.base import Runner
from .runner.docker import DockerOptions, DockerRunner
from .runs.manager import RunManager


def _configure_logging() -> None:
    """Show the app's own INFO logs (runs, scheduler) next to uvicorn's."""
    logger = logging.getLogger("dbtui")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False


def create_app(settings: Settings | None = None, runner: Runner | None = None, scheduler: bool = True) -> FastAPI:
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
        # One runner per process: it tracks the runs it started.
        run_with = runner or DockerRunner(DockerOptions(cpus=st.run_cpus, memory=st.run_memory, network=st.run_network))
        app.state.manager = RunManager(st, run_with, app.state.sessions)
        app.state.manager.recover_interrupted()
        app.state.scheduler = Scheduler(app.state.sessions, app.state.manager, poll_seconds=st.scheduler_poll_seconds)
        if scheduler and st.scheduler_enabled:
            app.state.scheduler.start()
        try:
            yield
        finally:
            await app.state.scheduler.stop()
            await app.state.manager.shutdown()
            engine.dispose()

    app = FastAPI(title="data-platform-dbtcore-ui API", version="0.3.0", lifespan=lifespan)

    @app.get("/api/v1/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for module in (connections, projects, jobs, runs, tokens):
        app.include_router(module.router, dependencies=[Depends(require_token)])
    return app


app = create_app()
