"""DockerRunner: one container per dbt run, on the local Docker daemon (the VM)."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass

from .base import RunResult, RunSpec


def container_name(run_id: str) -> str:
    return f"dbtui-run-{run_id}"


@dataclass(frozen=True)
class DockerOptions:
    cpus: str = "1"
    memory: str = "2g"
    network: str = ""  # "" = Docker's default bridge network
    hardened: bool = True  # read-only root, no capabilities, no privilege gain (see HARDENING)
    pids: int = 512  # most processes (and threads) a container may start
    tmp_size: str = "512m"  # the writable /tmp (HOME) of a hardened container


def hardening_args(opts: DockerOptions) -> list[str]:
    """What a dbt container may not do. dbt only writes in the mounted project folder and HOME (/tmp),
    needs no Linux capabilities, and never needs to gain privileges (setuid binaries, sudo)."""
    args = ["--pids-limit", str(opts.pids)]
    if opts.hardened:
        args += [
            "--read-only",
            "--tmpfs",
            f"/tmp:rw,nosuid,nodev,size={opts.tmp_size}",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
        ]
    return args


def build_docker_command(spec: RunSpec, opts: DockerOptions, user: str | None = None) -> list[str]:
    """Build the ``docker run`` argv. Pure function so it is easy to unit-test.

    - Secrets are passed as ``-e NAME`` (value read from the docker CLI's environment), never
      ``-e NAME=value``, so they do not appear in process listings.
    - The container runs as the API's own user, so files it writes in the checkout can be
      cleaned up afterwards.
    - dbt arguments come after the image name, so they cannot become ``docker run`` options.
    - ``--init`` keeps dbt from being PID 1, which ignores signals it has no handler for, and
      ``docker stop`` sends SIGINT: dbt treats it as Ctrl-C and cancels its open queries.
    """
    cmd = [
        "docker",
        "run",
        "--rm",
        "--init",
        "--stop-signal",
        "SIGINT",
        "--name",
        container_name(spec.run_id),
        "--label",
        f"dbtui.run_id={spec.run_id}",
        "--cpus",
        opts.cpus,
        "--memory",
        opts.memory,
        *hardening_args(opts),
        "-v",
        f"{spec.project_dir}:/workspace",
        "-v",
        f"{spec.profiles_dir}:/dbtui-profiles:ro",
        "-w",
        "/workspace",
        # Not secrets: where dbt finds profiles.yml, and a writable HOME for an arbitrary uid.
        "-e",
        "DBT_PROFILES_DIR=/dbtui-profiles",
        "-e",
        "HOME=/tmp",
    ]
    if user:
        cmd += ["--user", user]
    if opts.network:
        cmd += ["--network", opts.network]
    for name in sorted(spec.env):
        cmd += ["-e", name]
    cmd += [spec.image, *spec.command]
    return cmd


def _current_user() -> str | None:
    if hasattr(os, "getuid"):
        return f"{os.getuid()}:{os.getgid()}"
    return None


class DockerRunner:
    """Keep one instance per process: it tracks the docker CLI processes it started."""

    def __init__(self, opts: DockerOptions) -> None:
        self._opts = opts
        self._procs: dict[str, asyncio.subprocess.Process] = {}

    async def start(self, spec: RunSpec) -> None:
        proc = await asyncio.create_subprocess_exec(
            *build_docker_command(spec, self._opts, _current_user()),
            # Keep PATH, HOME, DOCKER_HOST... and add the run's secrets for `-e NAME`.
            env={**os.environ, **spec.env},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        self._procs[spec.run_id] = proc

    async def logs(self, run_id: str) -> AsyncIterator[str]:
        proc = self._procs[run_id]
        assert proc.stdout is not None
        async for line in proc.stdout:
            yield line.decode(errors="replace").rstrip("\r\n")

    async def wait(self, run_id: str) -> RunResult:
        proc = self._procs[run_id]
        try:
            code = await proc.wait()
        finally:
            self._procs.pop(run_id, None)
        return RunResult(exit_code=code)

    async def cancel(self, run_id: str, retry_seconds: float = 0.5) -> None:
        proc = self._procs.get(run_id)
        if proc is None:
            return
        # `docker run` may still be pulling the image or creating the container, and a stop
        # before the container exists does nothing. Retry until a stop succeeds or the
        # docker CLI has exited.
        while proc.returncode is None:
            stop = await asyncio.create_subprocess_exec(
                "docker",
                "stop",
                "--time",
                "10",
                container_name(run_id),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            if await stop.wait() == 0:
                return
            await asyncio.sleep(retry_seconds)
