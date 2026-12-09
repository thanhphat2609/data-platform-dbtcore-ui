"""Fetch a project's repository for one run (or to test access)."""

from __future__ import annotations

import asyncio
import re
import shutil
from pathlib import Path

from ..git.access import GitAccess, git_env

SHA = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


class CheckoutError(Exception):
    pass


async def run_git(*args: str, env: dict[str, str], cwd: Path | None = None) -> str:
    proc = await asyncio.create_subprocess_exec(
        "git",
        *args,
        cwd=cwd,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    text = out.decode(errors="replace").strip()
    if proc.returncode != 0:
        raise CheckoutError(text or f"git {args[0]} failed")
    return text


class Git:
    """git commands against one repository URL with one set of credentials."""

    def __init__(self, url: str, access: GitAccess | None, scratch: Path, known_hosts: Path) -> None:
        self.url = url
        self._access = access
        self._secret_dir = scratch / ".git-credentials"  # never inside a mounted directory
        self._known_hosts = known_hosts

    async def __aenter__(self) -> Git:
        self._env = git_env(self.url, self._access, self._secret_dir, self._known_hosts)
        return self

    async def __aexit__(self, *_exc: object) -> None:
        shutil.rmtree(self._secret_dir, ignore_errors=True)

    async def clone(self, dest: Path, branch: str, sha: str | None = None, pull_request: int | None = None) -> str:
        """Check out ``sha`` if given (falling back to the pull request's head ref), else the tip of
        ``branch``. Shallow. Returns the checked-out commit SHA."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        if sha is None:
            # "--" ends options, so a URL can never be read as a git flag.
            await run_git("clone", "--depth", "1", "--branch", branch, "--", self.url, str(dest), env=self._env)
            return await run_git("rev-parse", "HEAD", cwd=dest, env=self._env)
        if not SHA.match(sha):
            raise CheckoutError("Invalid commit SHA")
        dest.mkdir(parents=True, exist_ok=True)
        await run_git("init", "--quiet", cwd=dest, env=self._env)
        try:
            await run_git("fetch", "--depth", "1", "--quiet", "--", self.url, sha, cwd=dest, env=self._env)
        except CheckoutError:
            # Servers that refuse fetching a bare SHA: fetch the ref that points at it.
            ref = f"refs/pull/{pull_request}/head" if pull_request else f"refs/heads/{branch}"
            await run_git("fetch", "--depth", "50", "--quiet", "--", self.url, ref, cwd=dest, env=self._env)
            await run_git("cat-file", "-e", f"{sha}^{{commit}}", cwd=dest, env=self._env)
        await run_git("checkout", "--quiet", "--detach", sha, cwd=dest, env=self._env)
        return await run_git("rev-parse", "HEAD", cwd=dest, env=self._env)

    async def branches(self) -> tuple[str | None, list[str]]:
        """(default branch, branch names) from ``git ls-remote``."""
        out = await run_git("ls-remote", "--symref", "--", self.url, "HEAD", "refs/heads/*", env=self._env)
        default, names = None, []
        for line in out.splitlines():
            if line.startswith("ref: ") and line.endswith("\tHEAD"):
                default = line[5:].split("\t")[0].removeprefix("refs/heads/")
            elif "\trefs/heads/" in line:
                names.append(line.split("\trefs/heads/", 1)[1])
        return default, sorted(names)
