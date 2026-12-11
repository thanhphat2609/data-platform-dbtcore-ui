import asyncio
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..connections.adapters import ADAPTERS, get_adapter, missing_required, prune_hidden, split_values
from ..connections.secrets import SecretBox, SecretsUnavailable
from ..connections.tester import ConnectionTester
from ..db.models import Connection, Environment, utcnow
from ..validation import check_project_name
from .deps import get_session, get_settings, get_tester, new_id, not_found, unprocessable

router = APIRouter(prefix="/api/v1", tags=["connections"])


class FieldOut(BaseModel):
    name: str
    label: str
    type: str
    required: bool
    default: str | int | bool | None
    help: str
    placeholder: str
    choices: list[tuple[str, str]]  # (value, label): shown as a list
    show_if: tuple[str, list[str]] | None  # (other field, its values): shown only then
    advanced: bool  # under "More options"
    multiline: bool


class AdapterOut(BaseModel):
    type: str
    label: str
    fields: list[FieldOut]
    schema_field: str
    schema_label: str  # what an environment calls its target schema (BigQuery: Dataset)


class ConnectionIn(BaseModel):
    name: str
    adapter: str
    values: dict[str, str | int | bool | None] = {}


class ConnectionPatch(BaseModel):
    name: str | None = None
    # Only the fields sent change. A secret that is not sent keeps its stored value.
    values: dict[str, str | int | bool | None] = {}


class ConnectionOut(BaseModel):
    id: str
    name: str
    adapter: str
    config: dict
    secrets_set: list[str]  # names of secret fields that have a stored value; values never leave
    created_at: datetime
    updated_at: datetime


def _out(conn: Connection, box: SecretBox) -> ConnectionOut:
    try:
        names = sorted(box.decrypt(conn.secrets_encrypted))
    except SecretsUnavailable:
        names = []
    return ConnectionOut(
        id=conn.id,
        name=conn.name,
        adapter=conn.adapter,
        config=conn.config,
        secrets_set=names,
        created_at=conn.created_at,
        updated_at=conn.updated_at,
    )


_FIELD_KEYS = tuple(FieldOut.model_fields)


@router.get("/adapters", response_model=list[AdapterOut])
def list_adapters() -> list[AdapterOut]:
    return [
        AdapterOut(
            type=a.type,
            label=a.label,
            schema_field=a.schema_field,
            schema_label=a.schema_label,
            fields=[FieldOut(**{k: getattr(f, k) for k in _FIELD_KEYS}) for f in a.fields],
        )
        for a in ADAPTERS.values()
    ]


@router.get("/connections", response_model=list[ConnectionOut])
def list_connections(s: Session = Depends(get_session), st: Settings = Depends(get_settings)) -> list[ConnectionOut]:
    box = SecretBox(st.secret_key)
    return [_out(c, box) for c in s.scalars(select(Connection).order_by(Connection.name))]


@router.post("/connections", response_model=ConnectionOut, status_code=201)
def create_connection(
    body: ConnectionIn, s: Session = Depends(get_session), st: Settings = Depends(get_settings)
) -> ConnectionOut:
    try:
        check_project_name(body.name)
        adapter = get_adapter(body.adapter)
        config, secrets = prune_hidden(adapter, *split_values(adapter, body.values))
        missing = missing_required(adapter, config, secrets)
        if missing:
            raise ValueError(f"Missing: {', '.join(missing)}")
        box = SecretBox(st.secret_key)
        conn = Connection(
            id=new_id(), name=body.name, adapter=adapter.type, config=config, secrets_encrypted=box.encrypt(secrets)
        )
    except (ValueError, SecretsUnavailable) as exc:
        raise unprocessable(ValueError(str(exc))) from None
    s.add(conn)
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, f"A connection named '{body.name}' already exists") from None
    return _out(conn, box)


@router.patch("/connections/{conn_id}", response_model=ConnectionOut)
def update_connection(
    conn_id: str, body: ConnectionPatch, s: Session = Depends(get_session), st: Settings = Depends(get_settings)
) -> ConnectionOut:
    conn = s.get(Connection, conn_id)
    if conn is None:
        raise not_found("Connection")
    try:
        box = SecretBox(st.secret_key)
        adapter = get_adapter(conn.adapter)
        config_upd, secrets_upd = split_values(adapter, body.values)  # also rejects unknown fields
        # An empty non-secret field clears it; an empty secret is ignored (never cleared by accident).
        cleared = {k for k, v in body.values.items() if v in (None, "")}
        config = {k: v for k, v in conn.config.items() if k not in cleared} | config_upd
        # Secrets: a value replaces; an empty value is ignored (never clears by accident).
        secrets = box.decrypt(conn.secrets_encrypted) | secrets_upd
        config, secrets = prune_hidden(adapter, config, secrets)  # e.g. the old password after a switch to a key
        missing = missing_required(adapter, config, secrets)
        if missing:
            raise ValueError(f"Missing: {', '.join(missing)}")
        if body.name is not None:
            conn.name = check_project_name(body.name)
        conn.config = config
        conn.secrets_encrypted = box.encrypt(secrets)
        conn.updated_at = utcnow()
    except (ValueError, SecretsUnavailable) as exc:
        raise unprocessable(ValueError(str(exc))) from None
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, f"A connection named '{body.name}' already exists") from None
    return _out(conn, box)


@router.delete("/connections/{conn_id}", status_code=204)
def delete_connection(conn_id: str, s: Session = Depends(get_session)) -> Response:
    conn = s.get(Connection, conn_id)
    if conn is None:
        raise not_found("Connection")
    if s.scalar(select(Environment.id).where(Environment.connection_id == conn_id).limit(1)):
        raise HTTPException(409, "Connection is used by an environment")
    s.delete(conn)
    s.commit()
    return Response(status_code=204)


class ConnectionTestOut(BaseModel):
    ok: bool
    output: list[str]
    hint: str | None


@router.post("/connections/{conn_id}/test", response_model=ConnectionTestOut)
async def test_connection(
    conn_id: str, request: Request, tester: ConnectionTester = Depends(get_tester)
) -> ConnectionTestOut:
    """Run ``dbt debug --connection`` with this connection's stored credentials. Admin only (it uses them)."""

    def load() -> Connection | None:
        with request.app.state.sessions() as s:
            conn = s.get(Connection, conn_id)
            if conn is not None:
                s.expunge(conn)
            return conn

    conn = await asyncio.to_thread(load)
    if conn is None:
        raise not_found("Connection")
    try:
        result = await tester.test(conn)
    except SecretsUnavailable as exc:
        raise unprocessable(ValueError(str(exc))) from None
    return ConnectionTestOut(ok=result.ok, output=result.output, hint=result.hint)
