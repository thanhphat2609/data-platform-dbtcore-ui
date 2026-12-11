"""Write the profiles.yml for one run from an environment and its connection."""

from pathlib import Path

import yaml

from .adapters import Adapter, visible

SECRET_ENV_PREFIX = "DBTUI_SECRET_"


class ProfileError(Exception):
    pass


def read_profile_name(project_dir: Path) -> str:
    """The `profile:` that dbt_project.yml asks for."""
    try:
        data = yaml.safe_load((project_dir / "dbt_project.yml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ProfileError(f"Cannot read dbt_project.yml: {exc}") from None
    name = data.get("profile")
    if not isinstance(name, str) or not name:
        raise ProfileError("dbt_project.yml has no `profile:` setting")
    return name


def secret_env_name(field: str) -> str:
    return SECRET_ENV_PREFIX + field.upper()


def build_profiles(
    profile_name: str,
    target: str,
    adapter: Adapter,
    config: dict,
    secrets: dict[str, str],
    schema: str,
    threads: int,
) -> tuple[str, dict[str, str]]:
    """Return (profiles.yml text, env vars for the secrets). Secret values are not in the text."""
    output: dict[str, object] = {"type": adapter.type, **adapter.extra}
    entered = {**config, **secrets}
    for f in adapter.fields:
        if not f.in_profile or not visible(adapter, f, entered):
            continue
        if f.type == "secret":
            if f.name in secrets:
                ref = "env_var('" + secret_env_name(f.name) + "')"
                # a JSON secret (BigQuery's key) must reach dbt as a mapping, not as a string
                output[f.name] = "{{ fromjson(" + ref + ") }}" if f.format == "json" else "{{ " + ref + " }}"
        elif f.name in config:
            output[f.name] = config[f.name]
        elif f.default is not None:
            output[f.name] = f.default
    if adapter.auth_field:
        method = entered.get(adapter.auth_field) or next(
            f.default for f in adapter.fields if f.name == adapter.auth_field
        )
        output.update(adapter.auth_profile.get(method, {}))
    output[adapter.schema_field] = schema
    output["threads"] = threads
    text = yaml.safe_dump({profile_name: {"target": target, "outputs": {target: output}}}, sort_keys=False)
    env = {secret_env_name(k): v for k, v in secrets.items()}
    return text, env


def write_profiles(dest_dir: Path, text: str) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / "profiles.yml"
    path.write_text(text, encoding="utf-8")
    path.chmod(0o644)  # readable by the run container's user; holds no secret values
