"""Clone a project's repository for one run."""
import asyncio
import os
from pathlib import Path


class CheckoutError(Exception):
    pass


async def _git(*args: str, cwd: Path | None = None) -> str:
    proc = await asyncio.create_subprocess_exec(
        "git", *args,
        cwd=cwd,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},  # never hang waiting for a password
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    text = out.decode(errors="replace").strip()
    if proc.returncode != 0:
        raise CheckoutError(text or f"git {args[0]} failed")
    return text


async def clone(git_url: str, branch: str, dest: Path) -> str:
    """Shallow-clone ``branch`` of ``git_url`` into ``dest``; return the commit SHA."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    # "--" ends options, so a URL can never be read as a git flag.
    await _git("clone", "--depth", "1", "--branch", branch, "--", git_url, str(dest))
    return await _git("rev-parse", "HEAD", cwd=dest)
