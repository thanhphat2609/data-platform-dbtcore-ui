"""Connection forms per dbt adapter, mirroring each adapter's profiles.yml fields.

Each field becomes an input in the UI. Secret fields are encrypted at rest, never returned by
the API, and reach dbt through env_var() so their values are not written to disk.
Only adapters listed here can be used; add one by describing its profile fields.
"""

from dataclasses import dataclass, field
from typing import Literal

FieldType = Literal["string", "integer", "secret"]


@dataclass(frozen=True)
class Field:
    name: str  # key in profiles.yml
    label: str
    type: FieldType = "string"
    required: bool = True
    default: str | int | None = None
    help: str = ""


@dataclass(frozen=True)
class Adapter:
    type: str  # dbt adapter type (profiles.yml `type:`)
    label: str
    default_image: str
    fields: tuple[Field, ...]
    schema_field: str = "schema"  # where the environment's target schema goes
    extra: dict = field(default_factory=dict)  # fixed keys added to the profile


_PG_LIKE = (
    Field("host", "Host"),
    Field("port", "Port", "integer", default=5432),
    Field("user", "User"),
    Field("password", "Password", "secret"),
    Field("dbname", "Database"),
)

ADAPTERS: dict[str, Adapter] = {
    "postgres": Adapter(
        "postgres",
        "PostgreSQL",
        "ghcr.io/dbt-labs/dbt-postgres:1.9.latest",
        _PG_LIKE + (Field("sslmode", "SSL mode", required=False, help="e.g. require, prefer, disable"),),
    ),
    "redshift": Adapter(
        "redshift",
        "Amazon Redshift",
        "ghcr.io/dbt-labs/dbt-redshift:1.9.latest",
        tuple(Field(f.name, f.label, f.type, f.required, 5439 if f.name == "port" else f.default) for f in _PG_LIKE),
    ),
    "snowflake": Adapter(
        "snowflake",
        "Snowflake",
        "ghcr.io/dbt-labs/dbt-snowflake:1.9.latest",
        (
            Field("account", "Account", help="Account identifier, e.g. xy12345.eu-west-1"),
            Field("user", "User"),
            Field("password", "Password", "secret"),
            Field("role", "Role", required=False),
            Field("warehouse", "Warehouse"),
            Field("database", "Database"),
        ),
    ),
}


def get_adapter(adapter_type: str) -> Adapter:
    try:
        return ADAPTERS[adapter_type]
    except KeyError:
        raise ValueError(f"Unsupported adapter '{adapter_type}'. Supported: {', '.join(ADAPTERS)}") from None


def split_values(adapter: Adapter, values: dict[str, object]) -> tuple[dict[str, object], dict[str, str]]:
    """Validate form values; return (plain config, secrets). Unknown keys are rejected."""
    known = {f.name: f for f in adapter.fields}
    unknown = set(values) - set(known)
    if unknown:
        raise ValueError(f"Unknown field(s) for {adapter.label}: {', '.join(sorted(unknown))}")
    config: dict[str, object] = {}
    secrets: dict[str, str] = {}
    for f in adapter.fields:
        value = values.get(f.name)
        if value in (None, ""):
            continue
        if f.type == "integer":
            try:
                value = int(value)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                raise ValueError(f"{f.label} must be a whole number") from None
        if f.type == "secret":
            secrets[f.name] = str(value)
        else:
            config[f.name] = check_no_jinja(value, f.label)
    return config, secrets


def missing_required(adapter: Adapter, config: dict, secrets: dict) -> list[str]:
    present = set(config) | set(secrets)
    return [f.label for f in adapter.fields if f.required and f.default is None and f.name not in present]


def check_no_jinja(value, label: str):  # noqa: ANN001, ANN201
    """dbt renders profiles.yml as Jinja: a value like {{ env_var('...') }} could expose secrets."""
    if isinstance(value, str) and ("{{" in value or "{%" in value or "{#" in value):
        raise ValueError(f"{label} must not contain template markers ({{{{, {{%, {{#)")
    return value
