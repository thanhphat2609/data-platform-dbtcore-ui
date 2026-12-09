"""Files of a Studio working copy: safe paths, the file list, reading and writing text.

Paths are relative to the repository root and use '/'. A path may not leave the working copy (no '..',
no absolute paths, no symlink pointing outside), and nothing under .git can be read or written.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

# Folders the file list leaves out: git internals, dbt output and installed packages.
HIDDEN_DIRS = {".git", "target", "dbt_packages", "dbt_modules", "logs", "node_modules", ".venv", "__pycache__"}
MAX_FILE_BYTES = 1_000_000
MAX_FILES = 5000
MAX_PATH = 400


class PathError(ValueError):
    pass


def safe_path(root: Path, rel: str) -> Path:
    """The absolute path of ``rel`` inside ``root``, or PathError."""
    if not rel or len(rel) > MAX_PATH or "\x00" in rel or "\\" in rel or rel.startswith("/"):
        raise PathError("Invalid path")
    parts = PurePosixPath(rel).parts
    if any(p in ("", ".", "..") for p in parts) or rel.endswith("/"):
        raise PathError("Invalid path")
    if ".git" in parts:
        raise PathError("Files under .git cannot be opened")
    full = root / Path(*parts)
    base = root.resolve()
    # resolve() follows symlinks, so a link that points outside the working copy is refused too.
    if not full.resolve().is_relative_to(base):
        raise PathError("Path is outside the project")
    return full


def list_files(root: Path) -> list[dict]:
    """Files in the working copy (not under HIDDEN_DIRS), sorted, with their size."""
    found: list[dict] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in HIDDEN_DIRS)
        here = Path(current)
        for name in sorted(files):
            full = here / name
            try:
                size = full.stat().st_size
            except OSError:  # a dangling symlink
                continue
            found.append({"path": full.relative_to(root).as_posix(), "size": size})
            if len(found) >= MAX_FILES:
                return found
    return found


def read_text(root: Path, rel: str) -> str:
    path = safe_path(root, rel)
    if not path.is_file():
        raise FileNotFoundError(rel)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise PathError("The file is too large to open here (over 1 MB)")
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise PathError("This is not a text file") from None


def write_text(root: Path, rel: str, content: str) -> None:
    path = safe_path(root, rel)
    if len(content.encode()) > MAX_FILE_BYTES:
        raise PathError("The file is too large (over 1 MB)")
    if path.is_symlink() or path.is_dir():
        raise PathError("This path cannot be written")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="")


def delete_file(root: Path, rel: str) -> None:
    path = safe_path(root, rel)
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(rel)
    path.unlink()
    _prune_empty(root, path.parent)


def move_file(root: Path, src: str, dest: str) -> None:
    source, target = safe_path(root, src), safe_path(root, dest)
    if not source.is_file() or source.is_symlink():
        raise FileNotFoundError(src)
    if target.exists():
        raise PathError(f"{dest} already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    source.rename(target)
    _prune_empty(root, source.parent)


def _prune_empty(root: Path, folder: Path) -> None:
    """Remove folders left empty (git does not keep them either)."""
    base = root.resolve()
    while folder.resolve() != base and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent
