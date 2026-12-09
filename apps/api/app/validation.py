"""Input checks for anything that ends up in a path, a git argument or a dbt argument."""

import re
from pathlib import PurePosixPath

PROJECT_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
GIT_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")

# First argument of a run: dbt subcommands that make sense to run from the UI or API.
DBT_SUBCOMMANDS = {
    "build",
    "run",
    "test",
    "seed",
    "snapshot",
    "compile",
    "deps",
    "ls",
    "list",
    "parse",
    "debug",
    "source",
    "docs",
    "retry",
    "show",
    "clone",
}


def check_project_name(name: str) -> str:
    if not PROJECT_NAME.match(name):
        raise ValueError("Use 1-64 lowercase letters, digits, '-' or '_', starting with a letter or digit")
    return name


def check_git_url(url: str, allow_local: bool) -> str:
    url = url.strip()
    if url.startswith("-"):
        raise ValueError("Invalid git URL")
    if url.startswith(("https://", "ssh://", "git@")):
        return url
    if allow_local and (url.startswith("/") or url.startswith("file://")):
        return url
    raise ValueError("Use an https:// or ssh git URL" + (" or a local path" if allow_local else ""))


def check_git_branch(branch: str) -> str:
    if not GIT_REF.match(branch) or ".." in branch:
        raise ValueError("Invalid branch name")
    return branch


def check_subdir(subdir: str) -> str:
    subdir = subdir.strip().strip("/")
    if not subdir:
        return ""
    path = PurePosixPath(subdir)
    if path.is_absolute() or any(part in ("..", ".") for part in path.parts) or "\\" in subdir:
        raise ValueError("Subdirectory must be a relative path inside the repository")
    return str(path)


def check_dbt_command(command: list[str]) -> list[str]:
    if not command:
        raise ValueError("Command must not be empty")
    if command[0] not in DBT_SUBCOMMANDS:
        raise ValueError(f"Unsupported dbt command '{command[0]}'. Allowed: {', '.join(sorted(DBT_SUBCOMMANDS))}")
    if len(command) > 50 or any(len(a) > 500 or "\x00" in a for a in command):
        raise ValueError("Command arguments are too long")
    return command
