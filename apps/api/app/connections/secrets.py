"""Encrypt connection secrets at rest (Fernet: AES-128-CBC + HMAC-SHA256)."""

import json

from cryptography.fernet import Fernet, InvalidToken


class SecretsUnavailable(Exception):
    """No (valid) DBTUI_SECRET_KEY is configured."""


class SecretBox:
    def __init__(self, key: str) -> None:
        try:
            self._fernet = Fernet(key.encode()) if key else None
        except ValueError:
            raise SecretsUnavailable("DBTUI_SECRET_KEY is not a valid Fernet key") from None

    def encrypt(self, secrets: dict[str, str]) -> str:
        if not secrets:
            return ""
        if self._fernet is None:
            raise SecretsUnavailable("Set DBTUI_SECRET_KEY to store connection secrets")
        return self._fernet.encrypt(json.dumps(secrets).encode()).decode()

    def decrypt(self, token: str) -> dict[str, str]:
        if not token:
            return {}
        if self._fernet is None:
            raise SecretsUnavailable("Set DBTUI_SECRET_KEY to use stored connection secrets")
        try:
            return json.loads(self._fernet.decrypt(token.encode()))
        except InvalidToken:
            raise SecretsUnavailable("Stored secrets cannot be decrypted with the current DBTUI_SECRET_KEY") from None
