"""The role each route needs, in one table, so the rules can be read (and tested) in one place.

Reading needs `viewer`. Writing needs `admin`, except the writes listed below. The Studio (each
person's working copy of a project) needs `developer`, for reading too. Project-limited API
tokens may only use the routes in PROJECT_ROUTES, and those routes check the project of what they touch.
"""

from fastapi import HTTPException

from .principal import Principal

API = "/api/v1"
VIEWER_WRITES = {
    ("POST", f"{API}/auth/logout"),
    ("POST", f"{API}/auth/password"),
    ("POST", f"{API}/tokens"),  # a token never gets more than its creator's role
    ("DELETE", f"{API}/tokens/{{token_id}}"),  # one's own tokens (admins: any)
}
DEVELOPER_WRITES = {
    ("POST", f"{API}/runs"),
    ("POST", f"{API}/runs/{{run_id}}/cancel"),
    ("POST", f"{API}/jobs"),
    ("PATCH", f"{API}/jobs/{{job_id}}"),
    ("DELETE", f"{API}/jobs/{{job_id}}"),
}
STUDIO = f"{API}/studio/"
ADMIN_READS = {("GET", f"{API}/users"), ("GET", f"{API}/audit")}
PROJECT_ROUTES = {
    ("GET", f"{API}/auth/me"),
    ("GET", f"{API}/projects"),
    ("GET", f"{API}/projects/{{project_id}}"),
    ("GET", f"{API}/jobs"),
    ("GET", f"{API}/jobs/{{job_id}}"),
    ("GET", f"{API}/runs"),
    ("POST", f"{API}/runs"),
    ("GET", f"{API}/runs/{{run_id}}"),
    ("POST", f"{API}/runs/{{run_id}}/cancel"),
    ("GET", f"{API}/runs/{{run_id}}/logs"),
    ("GET", f"{API}/runs/{{run_id}}/results"),
    ("GET", f"{API}/environments/{{env_id}}/lineage"),
    ("GET", f"{API}/environments/{{env_id}}/lineage/node"),
}


def required_role(method: str, path: str) -> str:
    key = (method, path)
    if path.startswith(STUDIO):
        return "developer"
    if method in ("GET", "HEAD"):
        return "admin" if key in ADMIN_READS else "viewer"
    if key in VIEWER_WRITES:
        return "viewer"
    if key in DEVELOPER_WRITES:
        return "developer"
    return "admin"


def authorize(principal: Principal, method: str, path: str) -> None:
    if principal.project_id is not None and (method, path) not in PROJECT_ROUTES:
        raise HTTPException(403, "This API token is limited to one project and cannot use this endpoint")
    role = required_role(method, path)
    if not principal.at_least(role):
        raise HTTPException(403, f"Needs the {role} role (you are {principal.role})")
