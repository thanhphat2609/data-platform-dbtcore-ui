"""/metrics: Prometheus metrics (any token or session; a viewer token is enough). Readiness is in main.py."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

from ..ops.metrics import render

router = APIRouter(prefix="/api/v1", tags=["ops"])


@router.get("/metrics", response_class=PlainTextResponse)
async def metrics(request: Request) -> PlainTextResponse:
    def build() -> str:
        with request.app.state.sessions() as s:
            return render(s, request.app.version)

    text = await asyncio.to_thread(build)
    return PlainTextResponse(text, media_type="text/plain; version=0.0.4")
