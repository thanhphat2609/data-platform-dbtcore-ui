"""The Studio: working copies per person, editing files, commit and push, pull, pull requests."""

import os

from .conftest import make_repo, setup_env
from .constants import AUTH
from .github_support import git_in, setup_job
from .users_support import add_user, setup_admin


def _studio(client, tmp_path):
    repo = make_repo(tmp_path)
    ids = setup_env(client, str(repo))
    admin = setup_admin(client)
    dev = add_user(client, admin, "ana.dev@example.com", "developer")
    base = f"/api/v1/studio/{ids['project']['id']}"
    return repo, ids, admin, dev, base


def _open(client, base, headers, branch="feature/orders", create_from="main", **extra):
    r = client.put(base, headers=headers, json={"branch": branch, "create_from": create_from, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_open_a_new_branch_edit_commit_and_push(client, tmp_path):
    repo, ids, admin, dev, base = _studio(client, tmp_path)
    first = client.get(base, headers=dev).json()
    assert first == {**first, "open": False, "dev_schema": "dbt_ana_dev"}
    assert "main" in client.get(f"{base}/branches", headers=dev).json()["branches"]

    ws = _open(client, base, dev, environment_id=ids["environment"]["id"])
    assert ws["open"] and ws["branch"] == "feature/orders" and ws["base_branch"] == "main"
    assert not ws["protected"] and ws["status"]["changes"] == [] and not ws["status"]["remote_exists"]
    files = [f["path"] for f in client.get(f"{base}/files", headers=dev).json()["files"]]
    assert files == ["analytics/dbt_project.yml"]

    path = "analytics/models/orders.sql"
    r = client.put(f"{base}/file", params={"path": path}, headers=dev, json={"content": "select 1 as id\n"})
    assert r.status_code == 204, r.text
    assert client.get(f"{base}/file", params={"path": path}, headers=dev).json()["content"] == "select 1 as id\n"
    changes = client.get(base, headers=dev).json()["status"]["changes"]
    assert changes == [{"path": path, "status": "added"}]
    assert "+select 1 as id" in client.get(f"{base}/diff", headers=dev).json()["diff"]

    r = client.post(f"{base}/commit", headers=dev, json={"message": "Add orders"})
    assert r.status_code == 200, r.text
    status = r.json()["status"]
    assert status["changes"] == [] and status["ahead"] == 0 and status["remote_exists"]
    # Pushed to the repository, as the person who committed.
    assert git_in(repo, "show", f"feature/orders:{path}") == "select 1 as id"
    assert git_in(repo, "log", "-1", "--format=%an <%ae> %s", "feature/orders") == (
        "ana.dev@example.com <ana.dev@example.com> Add orders"
    )
    audit = client.get("/api/v1/audit", headers=admin, params={"action": "studio."}).json()
    assert [(e["action"], e["detail"]) for e in audit][0][0] == "studio.commit"
    assert audit[0]["detail"].startswith("feature/orders ")
    assert "studio.open" in [e["action"] for e in audit]
    # Saving files is not audited: it changes only one's own working copy.
    assert not [e for e in audit if e["action"].startswith("studio.file")]


def test_rename_delete_discard_and_switch(client, tmp_path):
    repo, ids, admin, dev, base = _studio(client, tmp_path)
    _open(client, base, dev)
    client.put(f"{base}/file", params={"path": "analytics/a.sql"}, headers=dev, json={"content": "a"})
    r = client.post(f"{base}/move", headers=dev, json={"from_path": "analytics/a.sql", "to_path": "analytics/b.sql"})
    assert r.status_code == 204
    r = client.post(
        f"{base}/move", headers=dev, json={"from_path": "analytics/b.sql", "to_path": "analytics/dbt_project.yml"}
    )
    assert r.status_code == 422 and "already exists" in r.text
    client.put(f"{base}/file", params={"path": "analytics/dbt_project.yml"}, headers=dev, json={"content": "x"})
    changes = {c["path"]: c["status"] for c in client.get(base, headers=dev).json()["status"]["changes"]}
    assert changes == {"analytics/b.sql": "added", "analytics/dbt_project.yml": "modified"}

    # Switching branches with changes would lose them.
    r = client.put(base, headers=dev, json={"branch": "main"})
    assert r.status_code == 409 and "Commit or discard" in r.text
    assert client.post(f"{base}/discard", headers=dev, json={"paths": ["README.md"]}).status_code == 422
    r = client.post(f"{base}/discard", headers=dev, json={"paths": ["analytics/dbt_project.yml"]})
    assert [c["path"] for c in r.json()["status"]["changes"]] == ["analytics/b.sql"]
    assert client.delete(f"{base}/file", params={"path": "analytics/b.sql"}, headers=dev).status_code == 204
    assert client.get(base, headers=dev).json()["status"]["changes"] == []

    ws = _open(client, base, dev, branch="main", create_from=None)
    assert ws["branch"] == "main" and ws["protected"]  # the qa environment deploys from main
    client.put(f"{base}/file", params={"path": "analytics/c.sql"}, headers=dev, json={"content": "c"})
    r = client.post(f"{base}/commit", headers=dev, json={"message": "straight to main"})
    assert r.status_code == 409 and "your own branch" in r.text
    assert client.post(f"{base}/discard", headers=dev, json={}).json()["status"]["changes"] == []
    # Creating a branch that exists, or opening one that does not, is refused.
    assert client.put(base, headers=dev, json={"branch": "main", "create_from": "main"}).status_code == 409
    assert client.put(base, headers=dev, json={"branch": "nope"}).status_code == 422
    assert client.put(base, headers=dev, json={"branch": "-x", "create_from": "main"}).status_code == 422


def test_paths_stay_inside_the_working_copy(client, tmp_path):
    repo, ids, admin, dev, base = _studio(client, tmp_path)
    _open(client, base, dev)
    root = client.app.state.studio.root(_user_id(client, dev), ids["project"]["id"])
    (tmp_path / "outside.txt").write_text("secret")
    os.symlink(tmp_path / "outside.txt", root / "analytics" / "link.txt")
    for bad in ("../outside.txt", "/etc/passwd", ".git/config", "analytics/../../x", "analytics/link.txt", "a\\b"):
        r = client.get(f"{base}/file", params={"path": bad}, headers=dev)
        assert r.status_code == 422, (bad, r.text)
    for bad in (".git/hooks/pre-commit", "../escape.sql", "analytics/link.txt"):
        r = client.put(f"{base}/file", params={"path": bad}, headers=dev, json={"content": "x"})
        assert r.status_code == 422, (bad, r.text)
    assert not (tmp_path / "escape.sql").exists() and (tmp_path / "outside.txt").read_text() == "secret"
    assert client.get(f"{base}/file", params={"path": "analytics/none.sql"}, headers=dev).status_code == 404
    (root / "analytics" / "bin.dat").write_bytes(b"\xff\xfe\x00")
    r = client.get(f"{base}/file", params={"path": "analytics/bin.dat"}, headers=dev)
    assert r.status_code == 422 and "not a text file" in r.text


def _user_id(client, headers) -> str:
    return client.get("/api/v1/auth/me", headers=headers).json()["user"]["id"]


def test_studio_is_per_person_and_needs_the_developer_role(client, tmp_path):
    repo, ids, admin, dev, base = _studio(client, tmp_path)
    viewer = add_user(client, admin, "vi@example.com", "viewer")
    other = add_user(client, admin, "duc@example.com", "developer")
    assert client.get(base, headers=viewer).status_code == 403
    assert client.get(f"{base}/files", headers=viewer).status_code == 403
    r = client.get(base, headers=AUTH)
    assert r.status_code == 403 and "for people" in r.text
    assert client.get("/api/v1/studio/nope", headers=dev).status_code == 404

    _open(client, base, dev)
    client.put(f"{base}/file", params={"path": "analytics/mine.sql"}, headers=dev, json={"content": "1"})
    assert client.get(base, headers=other).json()["open"] is False  # each person has their own copy
    assert client.get(f"{base}/files", headers=other).status_code == 409
    _open(client, base, other, branch="feature/duc")
    files = [f["path"] for f in client.get(f"{base}/files", headers=other).json()["files"]]
    assert "analytics/mine.sql" not in files

    # Deleting the project deletes everyone's working copies.
    root = client.app.state.studio.root(_user_id(client, dev), ids["project"]["id"])
    assert root.is_dir()
    client.delete(f"/api/v1/environments/{ids['environment']['id']}", headers=admin)
    assert client.delete(f"/api/v1/projects/{ids['project']['id']}", headers=admin).status_code == 204
    assert not root.exists()


def test_pull_brings_in_commits_pushed_elsewhere(client, tmp_path):
    repo, ids, admin, dev, base = _studio(client, tmp_path)
    _open(client, base, dev)
    client.put(f"{base}/file", params={"path": "analytics/a.sql"}, headers=dev, json={"content": "a\n"})
    client.post(f"{base}/commit", headers=dev, json={"message": "a"})
    # Someone else pushes to the same branch.
    git_in(repo, "checkout", "-q", "feature/orders")
    (repo / "analytics" / "b.sql").write_text("b\n")
    git_in(repo, "add", ".")
    git_in(repo, "commit", "-q", "-m", "b")
    git_in(repo, "checkout", "-q", "main")

    client.put(f"{base}/file", params={"path": "analytics/a.sql"}, headers=dev, json={"content": "changed\n"})
    r = client.post(f"{base}/pull", headers=dev)
    assert r.status_code == 409 and "before pulling" in r.text
    client.post(f"{base}/discard", headers=dev, json={})
    r = client.post(f"{base}/pull", headers=dev)
    assert r.status_code == 200, r.text
    assert r.json()["status"]["behind"] == 0
    assert client.get(f"{base}/file", params={"path": "analytics/b.sql"}, headers=dev).json()["content"] == "b\n"


def test_pull_request_through_the_github_app(gh, fake_github):
    proj, env, _ = setup_job(gh)
    gh.patch(f"/api/v1/projects/{proj['id']}", headers=AUTH, json={"git_auth": "github_app"})
    admin = setup_admin(gh)
    dev = add_user(gh, admin, "ana@example.com", "developer")
    base = f"/api/v1/studio/{proj['id']}"
    _open(gh, base, dev, branch="feature/pr")
    body = {"title": "Orders model", "body": "Adds orders"}
    gh.put(f"{base}/file", params={"path": "analytics/o.sql"}, headers=dev, json={"content": "select 1"})
    assert gh.post(f"{base}/pull-request", headers=dev, json=body).status_code == 409  # not pushed yet
    gh.post(f"{base}/commit", headers=dev, json={"message": "orders"})

    r = gh.post(f"{base}/pull-request", headers=dev, json=body)
    assert r.status_code == 200, r.text
    assert r.json() == {"url": "https://github.com/acme/shop/pull/7", "kind": "created"}
    assert fake_github.pulls[0] == {**body, "head": "feature/pr", "base": "main", "html_url": r.json()["url"]}
    again = gh.post(f"{base}/pull-request", headers=dev, json=body).json()
    assert again["kind"] == "existing" and len(fake_github.pulls) == 1
    actions = [e["action"] for e in gh.get("/api/v1/audit", headers=admin).json()]
    assert actions.count("studio.pull_request") == 1


def test_pull_request_link_without_the_app(gh, fake_github):
    proj, env, _ = setup_job(gh)  # public repository: no App access
    admin = setup_admin(gh)
    dev = add_user(gh, admin, "ana@example.com", "developer")
    base = f"/api/v1/studio/{proj['id']}"
    _open(gh, base, dev, branch="feature/link")
    gh.put(f"{base}/file", params={"path": "analytics/o.sql"}, headers=dev, json={"content": "select 1"})
    gh.post(f"{base}/commit", headers=dev, json={"message": "orders"})
    r = gh.post(f"{base}/pull-request", headers=dev, json={"title": "t"}).json()
    assert r == {"url": "https://github.com/acme/shop/compare/main...feature/link?expand=1", "kind": "compare"}
    assert fake_github.pulls == []
