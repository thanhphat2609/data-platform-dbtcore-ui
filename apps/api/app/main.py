from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from .api import connections, projects, runs
from .auth import require_token
from .config import Settings, settings as default_settings
from .db.session import make_engine, migrate, session_factory
from .runner.base import Runner
from .runner.docker import DockerOptions, DockerRunner
from .runs.manager import RunManager


def create_app(settings: Settings | None = None, runner: Runner | None = None) -> FastAPI:
    st = settings or default_settings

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
        try:
            yield
        finally:
            await app.state.manager.shutdown()
            engine.dispose()

    app = FastAPI(title="data-platform-dbtcore-ui API", version="0.2.0", lifespan=lifespan)

    @app.get("/api/v1/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for module in (connections, projects, runs):
        app.include_router(module.router, dependencies=[Depends(require_token)])
    return app


app = create_app()
