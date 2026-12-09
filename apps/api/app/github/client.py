"""GitHub App client: app JWT, installation tokens, check runs.

Configured with DBTUI_GITHUB_APP_ID and a private key (DBTUI_GITHUB_APP_PRIVATE_KEY or
DBTUI_GITHUB_APP_PRIVATE_KEY_FILE). Works with GitHub Enterprise Server through
DBTUI_GITHUB_API_URL. Tokens and keys are never logged.
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from ..config import Settings


class GitHubError(Exception):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def app_jwt(app_id: str, key: rsa.RSAPrivateKey, now: float | None = None) -> str:
    """RS256 JWT that authenticates as the App (valid ~9 minutes; GitHub allows 10)."""
    now = int(now if now is not None else time.time())
    header = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({"iat": now - 60, "exp": now + 540, "iss": app_id}).encode())
    signing_input = f"{header}.{payload}".encode()
    signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64(signature)}"


def web_host(api_url: str) -> str:
    """github.com for api.github.com; the server's host for GitHub Enterprise (…/api/v3)."""
    host = (urlsplit(api_url).hostname or "").lower()
    return "github.com" if host == "api.github.com" else host


@dataclass
class _Cached:
    token: str
    expires: float


class GitHubApp:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.api_url = settings.github_api_url.rstrip("/")
        self.host = web_host(self.api_url)
        self.app_id = settings.github_app_id.strip()
        self._key_text = settings.github_app_private_key.replace("\\n", "\n").strip()
        self._key_file = settings.github_app_private_key_file
        self._key: rsa.RSAPrivateKey | None = None
        self._transport = transport
        self._installations: dict[str, tuple[int, float]] = {}  # repo -> (installation id, cached at)
        self._tokens: dict[int, _Cached] = {}
        self._lock = asyncio.Lock()

    # ---- configuration ---------------------------------------------------------------------

    @property
    def configured(self) -> bool:
        return bool(self.app_id and (self._key_text or self._key_file))

    def _private_key(self) -> rsa.RSAPrivateKey:
        if self._key is None:
            if not self.configured:
                raise GitHubError("The GitHub App is not configured (DBTUI_GITHUB_APP_ID and its private key)")
            try:
                pem = self._key_text.encode() if self._key_text else Path(self._key_file).read_bytes()
                key = serialization.load_pem_private_key(pem, password=None)
            except (OSError, ValueError, TypeError):
                raise GitHubError("The GitHub App private key cannot be read") from None
            if not isinstance(key, rsa.RSAPrivateKey):
                raise GitHubError("The GitHub App private key must be an RSA key")
            self._key = key
        return self._key

    # ---- HTTP ------------------------------------------------------------------------------

    async def _request(self, method: str, path: str, token: str, json_body: dict | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "dbtcore-ui",
        }
        try:
            async with httpx.AsyncClient(base_url=self.api_url, transport=self._transport, timeout=20) as client:
                resp = await client.request(method, path, headers=headers, json=json_body)
        except httpx.HTTPError as exc:
            raise GitHubError(f"GitHub is unreachable: {type(exc).__name__}") from None
        if resp.status_code >= 400:
            try:
                message = resp.json().get("message", "")
            except ValueError:
                message = ""
            raise GitHubError(f"GitHub {method} {path}: {resp.status_code} {message}".strip())
        return resp.json() if resp.content else {}

    def _jwt(self) -> str:
        return app_jwt(self.app_id, self._private_key())

    async def app_info(self) -> dict:
        return await self._request("GET", "/app", self._jwt())

    async def installation_id(self, repo: str) -> int:
        cached = self._installations.get(repo)
        if cached and time.time() - cached[1] < 600:
            return cached[0]
        data = await self._request("GET", f"/repos/{repo}/installation", self._jwt())
        self._installations[repo] = (int(data["id"]), time.time())
        return int(data["id"])

    async def installation_token(self, repo: str) -> str:
        """A token for the App's installation on ``repo`` (cached until 5 minutes before expiry)."""
        installation = await self.installation_id(repo)
        async with self._lock:
            cached = self._tokens.get(installation)
            if cached and cached.expires - time.time() > 300:
                return cached.token
            data = await self._request("POST", f"/app/installations/{installation}/access_tokens", self._jwt())
            # Expiry is an hour; keep a conservative 50 minutes rather than parsing timestamps.
            self._tokens[installation] = _Cached(data["token"], time.time() + 3000)
            return data["token"]

    async def create_check_run(self, repo: str, body: dict) -> int:
        data = await self._request("POST", f"/repos/{repo}/check-runs", await self.installation_token(repo), body)
        return int(data["id"])

    async def update_check_run(self, repo: str, check_run_id: int, body: dict) -> None:
        await self._request(
            "PATCH", f"/repos/{repo}/check-runs/{check_run_id}", await self.installation_token(repo), body
        )

    async def find_pull_request(self, repo: str, branch: str) -> str | None:
        """The URL of the open pull request from ``branch`` (same repository), if there is one."""
        owner = repo.split("/")[0]
        token = await self.installation_token(repo)
        found = await self._request("GET", f"/repos/{repo}/pulls?state=open&head={owner}:{branch}", token)
        return found[0]["html_url"] if isinstance(found, list) and found else None

    async def create_pull_request(self, repo: str, head: str, base: str, title: str, body: str) -> str:
        data = await self._request(
            "POST",
            f"/repos/{repo}/pulls",
            await self.installation_token(repo),
            {"title": title, "head": head, "base": base, "body": body},
        )
        return data["html_url"]
