"""Lineage of an environment's dbt project and results of a run, read from stored dbt artifacts.

Nothing here runs dbt: the data comes from the manifest.json and run_results.json that runs keep.
An environment has a lineage once one of its runs has parsed the project (any dbt command does).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..artifacts.lineage import lineage, node_detail, run_results
from ..artifacts.schemas import Lineage, NodeDetail, RunResults
from ..auth import current
from ..config import Settings
from ..db.models import Environment, Run
from ..users.principal import Principal
from .deps import get_session, get_settings, not_found

router = APIRouter(prefix="/api/v1", tags=["lineage"])


@router.get("/environments/{env_id}/lineage", response_model=Lineage)
def environment_lineage(
    env_id: str,
    s: Session = Depends(get_session),
    st: Settings = Depends(get_settings),
    who: Principal = Depends(current),
) -> Lineage:
    env = s.get(Environment, env_id)
    if env is None or not who.sees(env.project_id):
        raise not_found("Environment")
    return lineage(s, st.artifacts_path, env_id)


@router.get("/environments/{env_id}/lineage/node", response_model=NodeDetail)
def lineage_node(
    env_id: str,
    id: str,
    s: Session = Depends(get_session),
    st: Settings = Depends(get_settings),
    who: Principal = Depends(current),
) -> NodeDetail:
    """One node (model, seed, snapshot, source...): columns, tests, code, recent results."""
    env = s.get(Environment, env_id)
    if env is None or not who.sees(env.project_id):
        raise not_found("Environment")
    detail = node_detail(s, st.artifacts_path, env_id, id)
    if detail is None:
        raise not_found("Node")
    return detail


@router.get("/runs/{run_id}/results", response_model=RunResults)
def results_of_run(
    run_id: str,
    s: Session = Depends(get_session),
    st: Settings = Depends(get_settings),
    who: Principal = Depends(current),
) -> RunResults:
    run = s.get(Run, run_id)
    if run is None or not who.sees(s.get(Environment, run.environment_id).project_id):
        raise not_found("Run")
    return run_results(s, st.artifacts_path, run)
