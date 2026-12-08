"""DockerRunner: one container per dbt run, on the local Docker daemon (the VM)."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from .base import RunResult, RunSpec, RunStatus


def container_name(run_id: str) -> str:
    return f"dbtui-run-{run_id}"


def build_docker_command(spec: RunSpec, image: str) -> list[str]:
    """Build the ``docker run`` argv. Pure function so it is easy to unit-test.

    Secrets are passed with ``-e NAME`` (value taken from the docker CLI's own environment),
    never as ``-e NAME=value``, so they do not appear in process listings.
    """
    cmd = [
        "docker", "run", "--rm",
        "--name", container_name(spec.run_id),
        "--cpus", "1", "--memory", "2g",
        "-v", f"{spec.project_dir}:/workspace",
        "-w", "/workspace",
    ]
    for name in sorted(spec.env):
        cmd += ["-e", name]
    cmd += [image, *spec.command]
    return cmd


class DockerRunner:
    def __init__(self, image: str) -> None:
        self._image = image
        self._procs: dict[str, asyncio.subprocess.Process] = {}

    async def start(self, spec: RunSpec) -> None:
        proc = await asyncio.create_subprocess_exec(
            *build_docker_command(spec, self._image),
            env=spec.env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        self._procs[spec.run_id] = proc

    async def logs(self, run_id: str) -> AsyncIterator[str]:
        proc = self._procs[run_id]
        assert proc.stdout is not None
        async for line in proc.stdout:
            yield line.decode(errors="replace").rstrip("\n")

    async def wait(self, run_id: str) -> RunResult:
        proc = self._procs[run_id]
        code = await proc.wait()
        status = RunStatus.SUCCESS if code == 0 else RunStatus.FAILED
        return RunResult(status=status, exit_code=code)

    async def cancel(self, run_id: str) -> None:
        stop = await asyncio.create_subprocess_exec("docker", "stop", container_name(run_id))
        await stop.wait()
