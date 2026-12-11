from collections.abc import Iterator
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from ..config import Settings
from ..runs.manager import RunManager


def new_id() -> str:
    return uuid4().hex[:12]


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


def get_manager(request: Request) -> RunManager:
    return request.app.state.manager


def get_tester(request: Request):  # noqa: ANN201
    return request.app.state.connection_tester


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def unprocessable(exc: ValueError) -> HTTPException:
    return HTTPException(422, str(exc))


def not_found(what: str) -> HTTPException:
    return HTTPException(404, f"{what} not found")
