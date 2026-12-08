"""DockerRunner against a fake `docker` CLI, so no Docker daemon is needed."""

import asyncio
import os
import stat
from pathlib import Path

from app.runner.base import RunSpec
from app.runner.docker import DockerOptions, DockerRunner

# `docker run` creates the "container" (a marker file) after a delay, as a slow image pull
# would, then runs until `docker stop` removes the marker. `docker stop` fails while the
# container does not exist yet, as the real CLI does.
FAKE_DOCKER = """#!/bin/sh
state="$FAKE_DOCKER_STATE"
case "$1" in
  run)
    sleep 1
    touch "$state/container"
    echo started
    i=0
    while [ -e "$state/container" ]; do
      sleep 0.1
      i=$((i + 1))
      [ "$i" -gt 100 ] && exit 0
    done
    exit 143 ;;
  stop)
    [ -e "$state/container" ] || exit 1
    rm "$state/container"
    exit 0 ;;
esac
exit 2
"""


async def test_cancel_before_container_exists_still_stops_it(tmp_path: Path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(FAKE_DOCKER)
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_DOCKER_STATE", str(tmp_path))

    runner = DockerRunner(DockerOptions(cpus="1", memory="1g", network=""))
    spec = RunSpec(run_id="r1", project_dir=str(tmp_path), command=["build"], image="img",
                   profiles_dir=str(tmp_path), env={})
    await runner.start(spec)
    # Cancel at once, while the fake is still "pulling": the first stops fail.
    await asyncio.wait_for(runner.cancel("r1", retry_seconds=0.1), timeout=10)
    lines = [line async for line in runner.logs("r1")]
    result = await asyncio.wait_for(runner.wait("r1"), timeout=10)
    assert lines == ["started"]
    assert result.exit_code == 143  # stopped, not finished on its own (exit 0)


async def test_cancel_unknown_run_is_a_noop():
    runner = DockerRunner(DockerOptions(cpus="1", memory="1g", network=""))
    await runner.cancel("missing")
