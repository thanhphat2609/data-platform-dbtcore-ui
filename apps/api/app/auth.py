"""API-token auth for every endpoint except health (UI, CI, Airflow, scripts)."""
import secrets

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)


def require_token(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    tokens = request.app.state.settings.token_set
    if cred is not None:
        for token in tokens:
            if secrets.compare_digest(cred.credentials.encode(), token.encode()):
                return
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API token",
                        headers={"WWW-Authenticate": "Bearer"})
