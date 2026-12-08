import uuid

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from .auth import require_token
from .config import settings
from .runner.base import RunSpec, Runner, RunStatus
from .runner.docker import DockerRunner

app = FastAPI(title="data-platform-dbtcore-ui API", version="0.1.0")

# Replaced by a real store (Postgres) in the first milestone; kept in memory for the skeleton.
_runs: dict[str, RunStatus] = {}


def get_runner() -> Runner:
    return DockerRunner(settings.dbt_image)


class TriggerRequest(BaseModel):
    project: str  # directory name under the workspace dir
    command: list[str] = ["build"]


class RunOut(BaseModel):
    run_id: str
    status: RunStatus


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/runs", response_model=RunOut, status_code=202, dependencies=[Depends(require_token)])
async def trigger_run(body: TriggerRequest, runner: Runner = Depends(get_runner)) -> RunOut:
    run_id = uuid.uuid4().hex[:12]
    spec = RunSpec(run_id=run_id, project_dir=f"{settings.workspace_dir}/{body.project}", command=body.command)
    await runner.start(spec)
    _runs[run_id] = RunStatus.RUNNING
    return RunOut(run_id=run_id, status=RunStatus.RUNNING)


@app.get("/api/v1/runs/{run_id}", response_model=RunOut, dependencies=[Depends(require_token)])
def get_run(run_id: str) -> RunOut:
    return RunOut(run_id=run_id, status=_runs.get(run_id, RunStatus.QUEUED))
