from fastapi.testclient import TestClient

from app.main import create_app

from .conftest import AUTH, FakeRunner, make_repo, reset_database, setup_env


def test_runs_left_running_by_a_crash_are_marked_failed(settings, tmp_path):
    runner = FakeRunner()
    runner.block = True
    app = create_app(settings, runner)
    with TestClient(app) as c:
        setup_env(c, str(make_repo(tmp_path)))
        run_id = c.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
        # Simulate a crash: mark it running in the DB and forget the task without cancelling.
        app.state.manager._tasks.clear()

    with TestClient(create_app(settings, FakeRunner())) as c:
        run = c.get(f"/api/v1/runs/{run_id}", headers=AUTH).json()
        assert run["status"] == "failed"
        assert run["error"] == "Interrupted: the API restarted"
        assert [task["status"] for task in run["tasks"]] == ["cancelled"]
    reset_database(settings)
