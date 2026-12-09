"""GitHub App: status for the UI, and the webhook GitHub calls.

The webhook is not behind API tokens: GitHub signs each delivery with the webhook secret
(X-Hub-Signature-256), and unsigned or wrongly signed deliveries are refused.
"""

import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth import require_token
from ..github.client import GitHubError
from ..github.webhooks import Outcome, handle_pull_request, handle_push, verify_signature
from .deps import new_id

log = logging.getLogger("dbtui.github")

WEBHOOK_PATH = "/api/v1/github/webhook"
MAX_BODY = 5 * 1024 * 1024  # GitHub caps payloads at 25 MB; the events used here are far smaller

router = APIRouter(prefix="/api/v1", tags=["github"])


class GitHubStatus(BaseModel):
    configured: bool
    app_id: str | None
    host: str
    webhook_secret_set: bool
    webhook_url: str | None  # paste into the App's settings; needs DBTUI_PUBLIC_URL
    public_url_set: bool
    app_name: str | None = None
    app_url: str | None = None
    error: str | None = None


@router.get("/github", response_model=GitHubStatus, dependencies=[Depends(require_token)])
async def github_status(request: Request, check: bool = False) -> GitHubStatus:
    """GitHub App configuration. With check=true, also call GitHub to confirm the key works."""
    st, gh = request.app.state.settings, request.app.state.github
    public = st.public_url.rstrip("/")
    out = GitHubStatus(
        configured=gh.configured,
        app_id=gh.app_id or None,
        host=gh.host,
        webhook_secret_set=bool(st.github_webhook_secret),
        public_url_set=bool(public),
        webhook_url=f"{public}{WEBHOOK_PATH}" if public else None,
    )
    if check and gh.configured:
        try:
            info = await gh.app_info()
            out.app_name, out.app_url = info.get("name"), info.get("html_url")
        except GitHubError as exc:
            out.error = str(exc)
    return out


@router.post(WEBHOOK_PATH.removeprefix("/api/v1"))
async def github_webhook(request: Request) -> dict:
    st = request.app.state.settings
    if not st.github_webhook_secret:
        raise HTTPException(503, "Set DBTUI_GITHUB_WEBHOOK_SECRET to accept GitHub webhooks")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(413, "Payload too large")
    if not verify_signature(st.github_webhook_secret, body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(401, "Invalid signature")
    event = request.headers.get("X-GitHub-Event", "")
    if event == "ping":
        return {"ok": True, "message": "pong"}
    if event not in ("pull_request", "push"):
        return {"ok": True, "message": f"Ignored event '{event}'"}
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(400, "Body is not JSON") from None

    host = request.app.state.github.host
    handler = handle_pull_request if event == "pull_request" else handle_push

    def plan() -> Outcome:
        with request.app.state.sessions() as s:
            return handler(s, payload, host, new_id)

    outcome = await asyncio.to_thread(plan)
    manager = request.app.state.manager
    for run_id in outcome.superseded:
        await manager.cancel(run_id)
    for run_id in outcome.created:
        manager.submit(run_id)
    if outcome.created:
        log.info("GitHub %s: %s", event, outcome.message)
    return {"ok": True, "message": outcome.message, "runs": outcome.created}
