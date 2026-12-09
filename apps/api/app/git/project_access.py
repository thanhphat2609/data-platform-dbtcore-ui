"""Changing a project's repository access: generate deploy keys, store tokens (encrypted)."""

from ..connections.secrets import SecretBox
from ..db.models import Project
from .access import check_auth_for_url, generate_deploy_key, host_of, repo_path_of


def github_repo(url: str) -> str | None:
    host = host_of(url)
    return repo_path_of(url) if host and (host == "github.com" or host.startswith("github.")) else None


def set_access(p: Project, box: SecretBox, mode: str, token: str | None, username: str | None, new_key: bool) -> None:
    """Apply a repository-access change. Raises ValueError (422) or SecretsUnavailable."""
    check_auth_for_url(mode, p.git_url)
    if mode == "deploy_key":
        if new_key or p.git_auth != "deploy_key" or not p.git_secret_encrypted:
            private, public = generate_deploy_key(f"dbtui-{p.name}")
            p.git_secret_encrypted, p.git_public_key = box.encrypt({"private_key": private}), public
    elif mode == "token":
        if token is not None and not token.strip():
            raise ValueError("The token must not be empty")
        if token is None and (p.git_auth != "token" or not p.git_secret_encrypted):
            raise ValueError("Give the token the server should use to clone")
        current = box.decrypt(p.git_secret_encrypted) if p.git_auth == "token" else {}
        secret = {
            "token": token.strip() if token else current["token"],
            "username": (username if username is not None else current.get("username", "")).strip(),
        }
        p.git_secret_encrypted, p.git_public_key = box.encrypt(secret), ""
    else:  # none / github_app: nothing stored
        p.git_secret_encrypted, p.git_public_key = "", ""
    p.git_auth = mode
