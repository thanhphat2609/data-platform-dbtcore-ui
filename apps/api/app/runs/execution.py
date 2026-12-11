"""Getting a run ready to execute: check out the code and write its profiles.yml.

Then one task at a time: ``run_container`` runs one dbt command in its own container.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..config import Settings
from ..connections.adapters import get_adapter
from ..connections.profiles import ProfileError, build_profiles, read_profile_name, write_profiles
from ..connections.secrets import SecretBox, SecretsUnavailable
from ..db.models import Connection, Environment, Project, Run
from ..git.access import AccessError, resolve_access
from ..runner.base import Runner, RunSpec
from ..runner.hints import missing_image_hint
from .checkout import CheckoutError, Git

PACKAGE_FILES = ("packages.yml", "dependencies.yml")
Say = Callable[[str], None]


class PrepareError(Exception):
    """The run cannot start; ``args[0]`` is the run's error, ``detail`` goes to the log."""

    def __init__(self, error: str, detail: str | None = None) -> None:
        super().__init__(error)
        self.detail = detail or error


@dataclass
class Prepared:
    sha: str
    project_dir: Path
    profiles_dir: Path
    image: str
    env: dict[str, str] = field(default_factory=dict)  # passed to containers by name only
    has_packages: bool = False


async def prepare(
    settings: Settings,
    secrets: SecretBox,
    github,  # noqa: ANN001  GitHubApp or None
    rows: tuple[Run, Environment, Project, Connection],
    run_dir: Path,
    say: Say,
) -> Prepared:
    run, env, project, conn = rows
    checkout_dir = run_dir / "repo"
    say(f"[dbtui] Environment '{env.name}' of project '{project.name}', connection '{conn.name}'")
    if run.pull_request:
        say(f"[dbtui] Pull request #{run.pull_request} into {run.git_branch}")
    what = run.requested_sha[:12] if run.requested_sha else run.git_branch
    say(f"[dbtui] Cloning {project.git_url} ({what})")
    try:
        access = await resolve_access(project, secrets, github)
        async with Git(project.git_url, access, run_dir, settings.known_hosts_path) as git:
            sha = await git.clone(checkout_dir, run.git_branch, run.requested_sha, run.pull_request)
    except AccessError as exc:
        raise PrepareError("Repository access failed", f"Repository access: {exc}") from None
    except CheckoutError as exc:
        raise PrepareError("Checkout failed", f"Checkout failed: {exc}") from None
    say(f"[dbtui] Checked out {sha[:12]}")

    project_dir = checkout_dir / project.subdir if project.subdir else checkout_dir
    if not (project_dir / "dbt_project.yml").is_file():
        raise PrepareError("dbt_project.yml not found", f"No dbt_project.yml in '{project.subdir or '.'}'")
    try:
        adapter = get_adapter(conn.adapter)
        profile_name = read_profile_name(project_dir)
        decrypted = secrets.decrypt(conn.secrets_encrypted)
    except (ValueError, ProfileError, SecretsUnavailable) as exc:
        raise PrepareError(str(exc)) from None
    schema = run.target_schema or env.target_schema  # pull request runs have their own
    profiles_text, secret_env = build_profiles(
        profile_name, env.name, adapter, conn.config, decrypted, schema, env.threads
    )
    profiles_dir = run_dir / "profiles"
    write_profiles(profiles_dir, profiles_text)
    say(f"[dbtui] Using profile '{profile_name}', target '{env.name}', schema '{schema}'")
    passthrough = {n: os.environ[n] for n in settings.passthrough_names if n in os.environ}
    return Prepared(
        sha=sha,
        project_dir=project_dir,
        profiles_dir=profiles_dir,
        image=settings.image_overrides.get(adapter.type, adapter.default_image),
        env={**passthrough, **secret_env},
        has_packages=any((project_dir / f).is_file() for f in PACKAGE_FILES),
    )


async def run_container(
    runner: Runner, spec: RunSpec, deadline: float, say: Say, stopped: Callable[[], bool]
) -> tuple[int, bool]:
    """Run one dbt command in its own container. Returns (exit code, timed out)."""

    async def pump() -> None:
        async for line in runner.logs(spec.run_id):
            say(line)
            if hint := missing_image_hint(line, spec.image):
                say(hint)

    await runner.start(spec)
    # Output is drained in its own task until the process ends, even after a timeout:
    # an unread pipe could otherwise block the docker CLI and the run would never finish.
    pump_task = asyncio.create_task(pump())
    if stopped():  # cancelled while the container was starting: a stop sent earlier found nothing
        await runner.cancel(spec.run_id)
    remaining = max(0.0, deadline - asyncio.get_running_loop().time())
    done, _ = await asyncio.wait({pump_task}, timeout=remaining)
    timed_out = not done
    if timed_out:
        await runner.cancel(spec.run_id)
        await pump_task
    result = await runner.wait(spec.run_id)
    return result.exit_code, timed_out
