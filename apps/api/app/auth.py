"""API-token auth for machine callers (CI, Airflow, scripts)."""
import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings

_bearer = HTTPBearer(auto_error=False)


def require_token(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    if cred is not None:
        for token in settings.token_set:
            if secrets.compare_digest(cred.credentials, token):
                return
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API token")
