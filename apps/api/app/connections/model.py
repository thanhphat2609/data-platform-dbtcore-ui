"""What a connection form is made of, and how its values are checked.

An `Adapter` describes one dbt adapter: the fields of its profile (`catalog.py` lists them). Each field becomes
an input in the UI, so the form shows what that database needs and nothing else. A field can depend on another
(`show_if`: the password only for password sign-in), be a choice, a yes/no, or sit under "More options".
Secret fields are encrypted at rest, never returned by the API, and reach dbt through env_var(), so their values
are not written to disk.
"""

import base64
import binascii
import json
import re
from dataclasses import dataclass, field
from typing import Literal

FieldType = Literal["string", "integer", "boolean", "secret"]
# How a secret is checked, stored and given to dbt: "text" as it is; "json" a JSON object, stored on one line and
# handed over with fromjson(); "base64" a private key (PEM or base64 DER), stored as one line of base64.
SecretFormat = Literal["text", "json", "base64"]
TRUE = {"true", "yes", "1", "on"}
FALSE = {"false", "no", "0", "off"}


@dataclass(frozen=True)
class Field:
    name: str  # key in profiles.yml (unless in_profile is False)
    label: str
    type: FieldType = "string"
    required: bool = True
    default: str | int | bool | None = None
    help: str = ""
    placeholder: str = ""
    choices: tuple[tuple[str, str], ...] = ()  # (value, label): shown as a list
    show_if: tuple[str, tuple[str, ...]] | None = None  # (other field, its values): shown and used only then
    advanced: bool = False  # under "More options"
    multiline: bool = False  # a text area (keys)
    format: SecretFormat = "text"
    in_profile: bool = True  # False: only steers the form (e.g. the sign-in method), never written to profiles.yml


@dataclass(frozen=True)
class Adapter:
    type: str  # dbt adapter type (profiles.yml `type:`)
    label: str
    default_image: str
    fields: tuple[Field, ...]
    schema_field: str = "schema"  # where the environment's target schema goes
    schema_label: str = "Schema"  # what the environment form calls it (BigQuery: Dataset)
    extra: dict = field(default_factory=dict)  # fixed keys added to the profile
    # Sign-in methods that need fixed profile keys: `auth_field`'s value -> keys (Snowflake OAuth: authenticator).
    auth_field: str = ""
    auth_profile: dict = field(default_factory=dict)


def visible(adapter: Adapter, f: Field, values: dict) -> bool:
    """Whether `f` applies, given the values entered (an unset dependency counts as its default)."""
    if f.show_if is None:
        return True
    other, allowed = f.show_if
    current = values.get(other)
    if current in (None, ""):
        current = next((g.default for g in adapter.fields if g.name == other), None)
    return str(current) in allowed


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
        if f.type == "secret":
            secrets[f.name] = _secret(f, str(value))
        else:
            config[f.name] = _plain(f, value)
    return config, secrets


def prune_hidden(adapter: Adapter, config: dict, secrets: dict) -> tuple[dict, dict]:
    """Drop values of fields that no longer apply (after the sign-in method changed, say)."""
    merged = {**config, **secrets}
    hidden = {f.name for f in adapter.fields if not visible(adapter, f, merged)}
    return (
        {k: v for k, v in config.items() if k not in hidden},
        {k: v for k, v in secrets.items() if k not in hidden},
    )


def missing_required(adapter: Adapter, config: dict, secrets: dict) -> list[str]:
    present = set(config) | set(secrets)
    merged = {**config, **secrets}
    return [
        f.label
        for f in adapter.fields
        if f.required and f.default is None and f.name not in present and visible(adapter, f, merged)
    ]


def _plain(f: Field, value: object) -> object:
    if f.type == "integer":
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise ValueError(f"{f.label} must be a whole number") from None
    if f.type == "boolean":
        text = str(value).strip().lower()
        if text not in TRUE | FALSE:
            raise ValueError(f"{f.label} must be yes or no")
        return text in TRUE
    text = str(value).strip()
    if f.choices and text not in {v for v, _ in f.choices}:
        raise ValueError(f"{f.label} must be one of: {', '.join(v for v, _ in f.choices)}")
    return check_no_jinja(text, f.label)


def _secret(f: Field, value: str) -> str:
    if f.format == "json":
        try:
            data = json.loads(value)
        except ValueError:
            raise ValueError(f"{f.label} must be the JSON file, pasted whole") from None
        if not isinstance(data, dict) or not {"client_email", "private_key"} <= set(data):
            raise ValueError(f"{f.label} must be a service account key (it has client_email and private_key)")
        return json.dumps(data, separators=(",", ":"))
    if f.format == "base64":
        return _private_key_line(f, value)
    return value


def _private_key_line(f: Field, value: str) -> str:
    """A PEM block or base64 DER to one line of base64: dbt reads it back from an environment variable."""
    body = re.sub(r"-----(BEGIN|END)[A-Z ]*-----|\s+", "", value)
    try:
        base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError(f"{f.label} must be a private key (the .p8 or .pem file, pasted whole)") from None
    if not body:
        raise ValueError(f"{f.label} is empty")
    return body


def check_no_jinja(value, label: str):  # noqa: ANN001, ANN201
    """dbt renders profiles.yml as Jinja: a value like {{ env_var('...') }} could expose secrets."""
    if isinstance(value, str) and ("{{" in value or "{%" in value or "{#" in value):
        raise ValueError(f"{label} must not contain template markers ({{{{, {{%, {{#)")
    return value
