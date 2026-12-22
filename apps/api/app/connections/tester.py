"""Test a saved connection: ``dbt debug --connection`` in a container, on a throw-away project.

Goes through the same ``Runner`` as runs, with a generated profile whose secrets are env_var() references.
The output is returned to the person, with secret values masked in case an adapter prints one.
"""

from __future__ import annotations

import asyncio
import os
import shutil
from dataclasses import dataclass, field
from uuid import uuid4

from ..config import Settings
from ..db.models import Connection
from ..runner.base import Runner, RunSpec
from ..runner.hints import missing_image_hint
from ..runs.execution import run_container
from .adapters import get_adapter
from .profiles import build_profiles, write_profiles
from .secrets import SecretBox

PROFILE = "dbtui_connection_test"
SCHEMA = "dbtui_connection_test"
TIMEOUT = 90.0
MAX_LINES = 200
_PROJECT = f"name: {PROFILE}\nversion: '1.0.0'\nconfig-version: 2\nprofile: {PROFILE}\n"


@dataclass
class TestResult:
    __test__ = False  # not a pytest class

    ok: bool
    output: list[str] = field(default_factory=list)
    hint: str | None = None


def mask(line: str, secrets: list[str]) -> str:
    for value in secrets:
        if len(value) >= 4:
            line = line.replace(value, "***")
    return line


class ConnectionTester:
    def __init__(self, settings: Settings, runner: Runner, max_parallel: int = 2) -> None:
        self._settings = settings
        self._runner = runner
        self._box = SecretBox(settings.secret_key)
        self._slots = asyncio.Semaphore(max_parallel)

    async def test(self, conn: Connection) -> TestResult:
        adapter = get_adapter(conn.adapter)
        secrets = self._box.decrypt(conn.secrets_encrypted)
        text, secret_env = build_profiles(PROFILE, "test", adapter, conn.config, secrets, SCHEMA, 1)
        image = self._settings.image_overrides.get(adapter.type, adapter.default_image)
        passthrough = {n: os.environ[n] for n in self._settings.passthrough_names if n in os.environ}
        work = self._settings.workspace_path / "connection-tests" / uuid4().hex[:12]
        project = work / "project"
        try:
            project.mkdir(parents=True)
            (project / "dbt_project.yml").write_text(_PROJECT, encoding="utf-8")
            write_profiles(work / "profiles", text)
            spec = RunSpec(
                run_id=f"test-{uuid4().hex[:12]}",
                project_dir=str(project),
                command=["debug", "--connection"],
                image=image,
                profiles_dir=str(work / "profiles"),
                env={**passthrough, **secret_env},
            )
            lines: list[str] = []
            hidden = list(secrets.values())

            def say(line: str) -> None:
                if len(lines) < MAX_LINES:
                    lines.append(mask(line, hidden))

            async with self._slots:
                deadline = asyncio.get_running_loop().time() + TIMEOUT
                code, timed_out = await run_container(self._runner, spec, deadline, say, lambda: False)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if timed_out:
            lines.append(f"[dbtui] No answer after {int(TIMEOUT)} seconds: check the host, port and firewall")
        ok = code == 0 and not timed_out
        hint = None if ok else next((h for line in lines if (h := missing_image_hint(line, image))), None)
        return TestResult(ok=ok, output=lines, hint=hint)
