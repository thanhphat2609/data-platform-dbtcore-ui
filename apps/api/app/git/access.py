"""How a run reaches a project's repository, without putting credentials in argv or logs.

- ``none``: public repository (or one the API host can already reach).
- ``deploy_key``: an SSH key pair generated here; the user adds the public key to the repository
  as a read-only deploy key. The private key is written to a 0600 file for the clone and deleted.
- ``token``: an HTTPS token (GitHub fine-grained PAT, GitLab token, ...), sent as an
  ``Authorization`` header that git reads from GIT_CONFIG_* environment variables, scoped to
  the repository's origin.
- ``github_app``: like ``token``, with a short-lived installation token of the GitHub App.

SSH host keys: the first connection to a host records its key in ``data_dir/ssh/known_hosts``
(accept-new); a changed key is refused afterwards. Pin keys up front by writing that file.
"""

from __future__ import annotations

import base64
import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

GIT_AUTH_MODES = ("none", "deploy_key", "token", "github_app")
DEFAULT_TOKEN_USERNAME = "x-access-token"  # GitHub; GitLab accepts any username with a token
_CONFIG_OVERRIDE = re.compile(r"^GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+|PARAMETERS)$")
_SCP_URL = re.compile(r"^[A-Za-z0-9._-]+@(?P<host>[A-Za-z0-9.-]+):(?P<path>[^/].*)$")


@dataclass(frozen=True, repr=False)
class GitAccess:
    """Credentials for one git command. repr is hidden so a secret never lands in a log."""

    ssh_private_key: str | None = None
    token: str | None = None
    username: str = DEFAULT_TOKEN_USERNAME

    def __repr__(self) -> str:
        kind = "ssh" if self.ssh_private_key else "token" if self.token else "none"
        return f"GitAccess({kind})"


def is_ssh_url(url: str) -> bool:
    return url.startswith("ssh://") or bool(_SCP_URL.match(url))


def is_https_url(url: str) -> bool:
    return url.startswith("https://")


def check_auth_for_url(mode: str, url: str) -> str:
    if mode not in GIT_AUTH_MODES:
        raise ValueError(f"Repository access must be one of: {', '.join(GIT_AUTH_MODES)}")
    if mode == "deploy_key" and not is_ssh_url(url):
        raise ValueError("A deploy key needs an SSH URL, like git@github.com:org/repo.git")
    if mode in ("token", "github_app") and not is_https_url(url):
        raise ValueError("Token access needs an https:// URL, like https://github.com/org/repo.git")
    if is_https_url(url) and "@" in (urlsplit(url).netloc or ""):
        raise ValueError("Do not put credentials in the URL: use repository access instead")
    return mode


def generate_deploy_key(comment: str) -> tuple[str, str]:
    """Return (private key in OpenSSH format, public key line)."""
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode()
    return private, f"{public} {comment}"


def host_of(url: str) -> str | None:
    match = _SCP_URL.match(url)
    if match:
        return match["host"].lower()
    try:
        return (urlsplit(url).hostname or "").lower() or None
    except ValueError:
        return None


def repo_path_of(url: str) -> str | None:
    """'owner/name' (lowercase, no .git) for a hosted repository URL, else None."""
    match = _SCP_URL.match(url)
    path = match["path"] if match else urlsplit(url).path
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) != 2 or not all(parts):
        return None
    return "/".join(parts).lower()


def git_env(url: str, access: GitAccess | None, secret_dir: Path, known_hosts: Path) -> dict[str, str]:
    """Environment for a git process. ``secret_dir`` must be private and deleted by the caller."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": ""}
    for name in [k for k in env if _CONFIG_OVERRIDE.match(k)]:  # ours are the only -c style overrides
        del env[name]
    if access is None:
        return env
    if access.token:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}/"
        basic = base64.b64encode(f"{access.username}:{access.token}".encode()).decode()
        env.update(
            {
                "GIT_CONFIG_COUNT": "1",
                # Scoped to the repository's origin, so a redirect elsewhere never receives it.
                "GIT_CONFIG_KEY_0": f"http.{origin}.extraHeader",
                "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
            }
        )
    if access.ssh_private_key:
        secret_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        key_file = secret_dir / "id_deploy"
        fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(access.ssh_private_key.rstrip("\n") + "\n")
        known_hosts.parent.mkdir(parents=True, exist_ok=True)
        env["GIT_SSH_COMMAND"] = " ".join(
            [
                "ssh",
                "-i",
                shlex.quote(str(key_file)),
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "IdentityAgent=none",
                "-o",
                "BatchMode=yes",
                "-o",
                "StrictHostKeyChecking=accept-new",
                "-o",
                f"UserKnownHostsFile={shlex.quote(str(known_hosts))}",
            ]
        )
    return env


class AccessError(Exception):
    """Credentials for the repository are missing or unusable."""


async def resolve_access(project, secret_box, github) -> GitAccess | None:  # noqa: ANN001
    """Credentials for a project's repository. ``github`` is the GitHubApp (or None)."""
    from ..connections.secrets import SecretsUnavailable  # local: avoids an import cycle

    mode = project.git_auth or "none"
    if mode == "none":
        return None
    if mode == "github_app":
        from ..github.client import GitHubError

        if github is None or not github.configured:
            raise AccessError("This project uses the GitHub App, which is not configured on this server")
        repo = repo_path_of(project.git_url)
        if repo is None or host_of(project.git_url) != github.host:
            raise AccessError(f"The repository is not on {github.host}, so the GitHub App cannot reach it")
        try:
            return GitAccess(token=await github.installation_token(repo))
        except GitHubError as exc:
            raise AccessError(f"GitHub App: {exc}") from None
    try:
        secret = secret_box.decrypt(project.git_secret_encrypted)
    except SecretsUnavailable as exc:
        raise AccessError(str(exc)) from None
    if mode == "deploy_key" and secret.get("private_key"):
        return GitAccess(ssh_private_key=secret["private_key"])
    if mode == "token" and secret.get("token"):
        return GitAccess(token=secret["token"], username=secret.get("username") or DEFAULT_TOKEN_USERNAME)
    raise AccessError("Repository credentials are missing: set them on the project")
