"""A Studio working copy: one person's clone of a project's repository, on their branch.

The clone's remote URL never holds credentials: each git command gets them through its environment
(``git_env``: GIT_CONFIG_* header or an SSH key file outside the working copy, deleted afterwards).
Commits are pushed at once, so the server holds no work that exists nowhere else for long.
"""

from __future__ import annotations

import asyncio
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from ..git.access import GitAccess, git_env

# dbt writes these into the project; keep them out of commits even if .gitignore forgets them.
EXCLUDES = ("target/", "dbt_packages/", "dbt_modules/", "logs/", ".user.yml")
MAX_DIFF = 400_000


class RepoError(Exception):
    pass


class Conflict(RepoError):
    """The operation would lose or overwrite work: the caller should get a 409."""


@dataclass
class Status:
    branch: str
    head: str | None
    changes: list[dict] = field(default_factory=list)  # {"path", "status": added|modified|deleted|renamed}
    ahead: int = 0  # local commits not pushed yet
    behind: int = 0  # commits on the remote branch not pulled yet
    remote_exists: bool = False


def _change(code: str) -> str:
    if "?" in code or "A" in code:
        return "added"
    if "D" in code:
        return "deleted"
    if "R" in code:
        return "renamed"
    return "modified"


class WorkingCopy:
    def __init__(self, root: Path, url: str, access: GitAccess | None, known_hosts: Path) -> None:
        self.root = root  # .../<project>/repo; credentials go next to it, never inside
        self.url = url
        self._access = access
        self._secret_dir = root.parent / ".git-credentials"
        self._known_hosts = known_hosts
        self._env: dict[str, str] | None = None
        self.author: tuple[str, str] = ("dbtui", "dbtui@localhost")

    async def __aenter__(self) -> WorkingCopy:
        self._env = git_env(self.url, self._access, self._secret_dir, self._known_hosts)
        return self

    async def __aexit__(self, *_exc: object) -> None:
        shutil.rmtree(self._secret_dir, ignore_errors=True)

    async def git(self, *args: str, cwd: Path | None = None, ok: tuple[int, ...] = (0,)) -> str:
        assert self._env is not None, "use 'async with'"
        name, email = self.author
        env = {
            **self._env,
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
        }
        proc = await asyncio.create_subprocess_exec(
            "git",
            *args,
            cwd=cwd or self.root,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await proc.communicate()
        if proc.returncode not in ok:
            text = (err or out).decode(errors="replace").strip()
            raise RepoError(text or f"git {args[0]} failed")
        return out.decode(errors="replace")

    @property
    def exists(self) -> bool:
        return (self.root / ".git").is_dir()

    # ---- setting up -----------------------------------------------------------------------

    async def remote_branches(self) -> tuple[str | None, list[str]]:
        out = await self.git("ls-remote", "--symref", "--", self.url, "HEAD", "refs/heads/*", cwd=self.root.parent)
        default, names = None, []
        for line in out.splitlines():
            if line.startswith("ref: ") and line.endswith("\tHEAD"):
                default = line[5:].split("\t")[0].removeprefix("refs/heads/")
            elif "\trefs/heads/" in line:
                names.append(line.split("\trefs/heads/", 1)[1])
        return default, sorted(names)

    async def clone(self, base: str) -> None:
        self.root.parent.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(self.root, ignore_errors=True)
        await self.git("clone", "--quiet", "--branch", base, "--", self.url, str(self.root), cwd=self.root.parent)
        exclude = self.root / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a", encoding="utf-8") as f:
            f.write("\n# dbtcore-ui Studio\n" + "\n".join(EXCLUDES) + "\n")

    async def switch(self, branch: str, create_from: str | None) -> None:
        """Check out ``branch``: the remote one if it exists, else a new branch from ``create_from``."""
        state = await self.status()
        if state.changes or state.ahead:
            raise Conflict("Commit or discard your changes before switching branches")
        source = branch if create_from is None else create_from
        await self.git("fetch", "--quiet", "origin", f"+refs/heads/{source}:refs/remotes/origin/{source}")
        await self.git("checkout", "--quiet", "-B", branch, f"refs/remotes/origin/{source}")
        if create_from is not None:  # a new branch must not track the branch it started from
            await self.git("branch", "--quiet", "--unset-upstream", ok=(0, 1, 128))

    # ---- reading --------------------------------------------------------------------------

    async def status(self) -> Status:
        branch = (await self.git("rev-parse", "--abbrev-ref", "HEAD")).strip()
        head = (await self.git("rev-parse", "--verify", "--quiet", "HEAD", ok=(0, 1))).strip() or None
        out = await self.git("status", "--porcelain=v1", "-z", "--untracked-files=all")
        changes, entries = [], out.split("\0")
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            if len(entry) < 4:
                continue
            code, path = entry[:2], entry[3:]
            if "R" in code:  # "-z" puts the old name of a rename in the next entry
                i += 1
            changes.append({"path": path, "status": _change(code)})
        state = Status(branch=branch, head=head, changes=changes)
        remote = f"refs/remotes/origin/{branch}"
        if (await self.git("rev-parse", "--verify", "--quiet", remote, ok=(0, 1))).strip():
            counts = await self.git("rev-list", "--left-right", "--count", f"{remote}...HEAD")
            behind, ahead = (int(n) for n in counts.split())
            state.ahead, state.behind, state.remote_exists = ahead, behind, True
        elif head:  # a branch never pushed: its commits that no remote branch has
            state.ahead = int((await self.git("rev-list", "--count", "HEAD", "--not", "--remotes")).strip())
        return state

    async def diff(self) -> str:
        await self.git("add", "--all", "--intent-to-add")  # show new files in the diff too
        text = await self.git("diff", "--no-color", "--no-ext-diff", "HEAD")
        return text if len(text) <= MAX_DIFF else text[:MAX_DIFF] + "\n... (diff truncated)\n"

    # ---- changing -------------------------------------------------------------------------

    async def discard(self, paths: list[str] | None) -> None:
        if paths is None:
            await self.git("reset", "--quiet", "--hard", "HEAD")
            await self.git("clean", "--quiet", "-fd")  # not -x: target/ and installed packages stay
            return
        for path in paths:
            await self.git("reset", "--quiet", "--", path, ok=(0, 1))
            if await self._in_head(path):
                await self.git("checkout", "--quiet", "HEAD", "--", path)
            else:
                await self.git("clean", "--quiet", "-f", "--", path)

    async def _in_head(self, path: str) -> bool:
        try:
            await self.git("cat-file", "-e", f"HEAD:{path}")
            return True
        except RepoError:
            return False

    async def commit(self, message: str) -> str:
        await self.git("add", "--all")
        if not (await self.git("diff", "--cached", "--name-only")).strip():
            raise RepoError("There are no changes to commit")
        await self._commit(message)
        return (await self.git("rev-parse", "HEAD")).strip()

    async def _commit(self, message: str) -> None:
        msg_file = self.root.parent / "COMMIT_MSG"
        msg_file.write_text(message.strip() + "\n", encoding="utf-8")
        try:
            await self.git("commit", "--quiet", "--no-verify", "--file", str(msg_file))
        finally:
            msg_file.unlink(missing_ok=True)

    async def push(self, branch: str) -> None:
        await self.git("push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
        await self.git("fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")

    async def pull(self, branch: str) -> None:
        """Bring in the remote branch's new commits (local commits not pushed yet go on top of them)."""
        await self.git("fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
        try:
            await self.git("rebase", "--quiet", f"refs/remotes/origin/{branch}")
        except RepoError:
            await self.git("rebase", "--abort", ok=(0, 1, 128))
            raise Conflict("Your changes conflict with the branch on the remote; nothing was changed") from None
