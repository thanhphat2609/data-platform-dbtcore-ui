"""The audit log: every successful change made through the API, plus sign-ins.

Changes are recorded by a middleware from the route that handled them, so a new endpoint is audited
without extra code. Action names are `<resource>.<verb>`, e.g. `job.update`, `run.cancel`.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import Request, Response
from sqlalchemy.orm import Session

from ..db.models import AuditEvent
from .principal import Principal

UNSAFE = {"POST", "PATCH", "PUT", "DELETE"}
VERBS = {"POST": "create", "PATCH": "update", "PUT": "update", "DELETE": "delete"}
SPECIAL = {
    ("POST", "/runs/{run_id}/cancel"): "run.cancel",
    ("POST", "/projects/{project_id}/check-access"): "project.check_access",
    ("POST", "/projects/{project_id}/environments"): "environment.create",
    ("DELETE", "/tokens/{token_id}"): "token.revoke",
    ("POST", "/auth/password"): "auth.password",
    ("POST", "/auth/logout"): "auth.logout",
    ("PUT", "/studio/{project_id}"): "studio.open",
    ("POST", "/studio/{project_id}/discard"): "studio.discard",
    ("POST", "/studio/{project_id}/pull"): "studio.pull",
    ("POST", "/studio/{project_id}/commands/{command_id}/cancel"): "studio.command_cancel",
    ("POST", "/notification-channels/{channel_id}/test"): "notification_channel.test",
}
SKIP = {"/auth/login", "/auth/setup", "/github/webhook"}  # recorded by the routes themselves, or not ours
# Saving files and trying queries in one's own working copy changes nothing others see: not audited.
# Commits, pull requests and terminal commands are, by their routes (with the branch, commit or command).
_STUDIO_SELF = ("file", "move", "compile", "preview", "commit", "pull-request", "commands")
SKIP |= {f"/studio/{{project_id}}/{name}" for name in _STUDIO_SELF}


def action_of(method: str, path: str) -> str | None:
    path = path.removeprefix("/api/v1")
    if path in SKIP:
        return None
    if (method, path) in SPECIAL:
        return SPECIAL[(method, path)]
    first = path.strip("/").split("/")[0]
    resource = first[:-1] if first.endswith("s") else first
    return f"{resource}.{VERBS.get(method, method.lower())}"


def record(
    s: Session,
    principal: Principal | None,
    action: str,
    target_id: str | None = None,
    detail: str | None = None,
    actor_name: str | None = None,
) -> None:
    s.add(
        AuditEvent(
            id=uuid4().hex[:12],
            actor_kind=principal.kind if principal else "anonymous",
            actor_id=principal.id if principal else None,
            actor_name=(actor_name or (principal.name if principal else "anonymous"))[:200],
            action=action,
            target_id=target_id,
            detail=detail[:2000] if detail else None,
        )
    )


async def audit_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    principal = getattr(request.state, "principal", None)
    route = request.scope.get("route")
    if request.method not in UNSAFE or principal is None or route is None or response.status_code >= 400:
        return response
    action = action_of(request.method, route.path)
    if action is None:
        return response
    params = request.scope.get("path_params") or {}
    target = next(iter(params.values()), None)
    if response.status_code in (201, 202) and response.headers.get("content-type", "").startswith("application/json"):
        body = b"".join([chunk async for chunk in response.body_iterator])  # type: ignore[attr-defined]
        try:
            created = json.loads(body).get("id")
            target = created if action.endswith(".create") and created else target
        except (ValueError, AttributeError):
            pass
        response = Response(body, response.status_code, dict(response.headers), response.media_type)

    def write() -> None:
        with request.app.state.sessions() as s:
            record(s, principal, action, target)
            s.commit()

    await asyncio.to_thread(write)
    return response
