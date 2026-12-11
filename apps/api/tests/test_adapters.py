"""The databases a connection can use: each one's fields, value checks, and the profile written for dbt."""

import json

import pytest
import yaml

from app.connections.adapters import ADAPTERS, get_adapter, missing_required, prune_hidden, split_values, visible
from app.connections.profiles import build_profiles

from .conftest import AUTH

KEY = {"type": "service_account", "client_email": "sa@p.iam.gserviceaccount.com", "private_key": "-----BEGIN-----\nx\n"}
PEM = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBg\nkqhkiG9w0BAQEFAASC\n-----END PRIVATE KEY-----\n"


def profile(adapter: str, values: dict, schema: str = "analytics"):
    a = get_adapter(adapter)
    config, secrets = prune_hidden(a, *split_values(a, values))
    assert not missing_required(a, config, secrets)
    text, env = build_profiles("p", "qa", a, config, secrets, schema, 4)
    return yaml.safe_load(text)["p"]["outputs"]["qa"], env


def test_the_databases_a_connection_can_use():
    assert {"postgres", "mysql", "sqlserver", "snowflake", "bigquery", "redshift"} == set(ADAPTERS)


@pytest.mark.parametrize("adapter", ADAPTERS.values(), ids=lambda a: a.type)
def test_every_adapter_describes_a_usable_form(adapter):
    names = [f.name for f in adapter.fields]
    assert len(names) == len(set(names))
    for f in adapter.fields:
        if f.show_if:  # depends on a field that exists, and on values that field offers
            other = next(g for g in adapter.fields if g.name == f.show_if[0])
            assert not other.choices or set(f.show_if[1]) <= {v for v, _ in other.choices}
        if f.choices and f.default is not None:
            assert f.default in {v for v, _ in f.choices}
        assert f.type != "secret" or not f.choices


def test_bigquery_profile_writes_the_dataset_and_hands_the_key_over_as_a_mapping():
    out, env = profile("bigquery", {"project": "my-proj", "keyfile_json": json.dumps(KEY, indent=2), "location": "EU"})
    assert out["type"] == "bigquery" and out["method"] == "service-account-json"
    assert out["project"] == "my-proj" and out["dataset"] == "analytics" and "schema" not in out
    assert out["keyfile_json"] == "{{ fromjson(env_var('DBTUI_SECRET_KEYFILE_JSON')) }}"
    assert json.loads(env["DBTUI_SECRET_KEYFILE_JSON"]) == KEY and "\n" not in env["DBTUI_SECRET_KEYFILE_JSON"]


@pytest.mark.parametrize("bad", ["not json", "[1]", json.dumps({"type": "service_account"})])
def test_bigquery_key_must_be_a_service_account_json(bad):
    with pytest.raises(ValueError, match="Service account key"):
        split_values(get_adapter("bigquery"), {"project": "p", "keyfile_json": bad})


def test_sqlserver_asks_only_for_what_the_sign_in_method_needs():
    a = get_adapter("sqlserver")
    base = {"server": "h", "database": "d"}
    assert missing_required(a, *split_values(a, base)) == ["User", "Password"]  # the default is SQL login
    sp = {**base, "authentication": "ActiveDirectoryServicePrincipal"}
    assert missing_required(a, *split_values(a, sp)) == ["Tenant ID", "Client ID", "Client secret"]
    out, env = profile("sqlserver", {**sp, "tenant_id": "t", "client_id": "c", "client_secret": "s"})
    assert "user" not in out and "password" not in out and out["client_id"] == "c"
    assert env == {"DBTUI_SECRET_CLIENT_SECRET": "s"}
    assert out["driver"] == "ODBC Driver 18 for SQL Server" and out["encrypt"] is True and out["trust_cert"] is False


def test_sqlserver_sql_login_profile():
    out, env = profile(
        "sqlserver", {"server": "h", "database": "d", "user": "u", "password": "pw", "trust_cert": "yes"}
    )
    assert out["authentication"] == "sql" and out["server"] == "h" and out["port"] == 1433
    assert out["trust_cert"] is True and out["password"] == "{{ env_var('DBTUI_SECRET_PASSWORD') }}"
    assert env == {"DBTUI_SECRET_PASSWORD": "pw"}


def test_mysql_profile():
    out, _ = profile("mysql", {"server": "h", "username": "u", "password": "pw"}, schema="marts")
    assert out["type"] == "mysql" and out["server"] == "h" and out["port"] == 3306 and out["schema"] == "marts"


def test_snowflake_password_or_key_pair():
    a = get_adapter("snowflake")
    base = {"account": "xy1", "user": "u", "warehouse": "w", "database": "d"}
    assert missing_required(a, *split_values(a, base)) == ["Password"]  # a connection saved before key pairs
    out, _ = profile("snowflake", {**base, "password": "pw"})
    assert "private_key" not in out and "auth_method" not in out and "password" in out
    keyed, env = profile(
        "snowflake", {**base, "auth_method": "keypair", "private_key": PEM, "private_key_passphrase": "x"}
    )
    assert "password" not in keyed and keyed["private_key"].startswith("{{ env_var(")
    assert env["DBTUI_SECRET_PRIVATE_KEY"] == "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC"  # one line, no PEM markers
    assert env["DBTUI_SECRET_PRIVATE_KEY_PASSPHRASE"] == "x"


def test_values_are_checked_and_typed():
    pg = get_adapter("postgres")
    config, _ = split_values(pg, {"port": "5439", "sslmode": "require", "connect_timeout": "5"})
    assert config == {"port": 5439, "sslmode": "require", "connect_timeout": 5}
    with pytest.raises(ValueError, match="SSL mode must be one of"):
        split_values(pg, {"sslmode": "sometimes"})
    with pytest.raises(ValueError, match="must be a whole number"):
        split_values(pg, {"port": "abc"})
    with pytest.raises(ValueError, match="yes or no"):
        split_values(get_adapter("sqlserver"), {"encrypt": "maybe"})
    with pytest.raises(ValueError, match="template markers"):
        split_values(pg, {"host": "{{ env_var('X') }}"})
    assert split_values(get_adapter("sqlserver"), {"encrypt": "no", "trust_cert": True})[0] == {
        "encrypt": False,
        "trust_cert": True,
    }


def test_a_field_that_no_longer_applies_is_dropped():
    a = get_adapter("sqlserver")
    config = {"authentication": "ActiveDirectoryServicePrincipal", "user": "old"}
    kept, secrets = prune_hidden(a, config, {"password": "old", "client_secret": "s"})
    assert "user" not in kept and secrets == {"client_secret": "s"}
    assert visible(a, next(f for f in a.fields if f.name == "user"), {}) is True  # the default is SQL login


def test_the_form_description_reaches_the_ui(client):
    adapters = {a["type"]: a for a in client.get("/api/v1/adapters", headers=AUTH).json()}
    assert list(adapters) == ["postgres", "mysql", "sqlserver", "snowflake", "bigquery", "redshift"]
    assert adapters["bigquery"]["schema_label"] == "Dataset" and adapters["bigquery"]["schema_field"] == "dataset"
    fields = {f["name"]: f for f in adapters["sqlserver"]["fields"]}
    assert fields["password"]["show_if"] == ["authentication", ["sql", "ActiveDirectoryPassword"]]
    assert fields["authentication"]["choices"][0] == ["sql", "SQL Server login"]
    assert fields["trust_cert"]["advanced"] and fields["trust_cert"]["type"] == "boolean"
    assert {f["name"]: f for f in adapters["bigquery"]["fields"]}["keyfile_json"]["multiline"] is True


def test_create_and_switch_the_sign_in_method_through_the_api(client):
    post = client.post(
        "/api/v1/connections",
        headers=AUTH,
        json={
            "name": "azure",
            "adapter": "sqlserver",
            "values": {"server": "h", "database": "d", "user": "u", "password": "pw"},
        },
    )
    assert post.status_code == 201, post.text
    assert post.json()["secrets_set"] == ["password"] and post.json()["config"]["user"] == "u"
    switch = client.patch(
        f"/api/v1/connections/{post.json()['id']}",
        headers=AUTH,
        json={"values": {"authentication": "ActiveDirectoryServicePrincipal"}},
    )
    assert switch.status_code == 422 and "Tenant ID" in switch.text  # the new method's fields are required
    done = client.patch(
        f"/api/v1/connections/{post.json()['id']}",
        headers=AUTH,
        json={
            "values": {
                "authentication": "ActiveDirectoryServicePrincipal",
                "tenant_id": "t",
                "client_id": "c",
                "client_secret": "s",
            }
        },
    )
    assert done.status_code == 200, done.text
    assert done.json()["secrets_set"] == ["client_secret"]  # the old password is gone
    assert "user" not in done.json()["config"]


def test_bigquery_key_is_stored_encrypted_and_never_returned(client):
    values = {"project": "my-proj", "keyfile_json": json.dumps(KEY), "location": "EU"}
    post = client.post(
        "/api/v1/connections", headers=AUTH, json={"name": "bq", "adapter": "bigquery", "values": values}
    )
    assert post.status_code == 201, post.text
    assert post.json()["secrets_set"] == ["keyfile_json"]
    assert "BEGIN" not in client.get("/api/v1/connections", headers=AUTH).text
    assert (
        client.post(
            "/api/v1/connections",
            headers=AUTH,
            json={"name": "bad", "adapter": "bigquery", "values": {**values, "keyfile_json": "x"}},
        ).status_code
        == 422
    )


def test_bigquery_oauth_methods():
    refresh = {
        "project": "p",
        "method": "oauth-secrets",
        "refresh_token": "rt",
        "client_id": "cid",
        "client_secret": "cs",
    }
    out, env = profile("bigquery", refresh)
    assert out["method"] == "oauth-secrets" and "keyfile_json" not in out
    assert out["token_uri"] == "https://oauth2.googleapis.com/token" and out["client_id"] == "cid"
    assert env == {"DBTUI_SECRET_REFRESH_TOKEN": "rt", "DBTUI_SECRET_CLIENT_SECRET": "cs"}
    adc, adc_env = profile("bigquery", {"project": "p", "method": "oauth"})
    assert adc["method"] == "oauth" and adc_env == {}
    a = get_adapter("bigquery")
    assert missing_required(a, *split_values(a, {"project": "p", "method": "oauth-secrets"})) == [
        "Refresh token",
        "OAuth client ID",
        "OAuth client secret",
    ]


def test_snowflake_oauth_and_access_token():
    base = {"account": "a", "user": "u", "warehouse": "w", "database": "d"}
    out, env = profile(
        "snowflake",
        {**base, "auth_method": "oauth", "oauth_client_id": "i", "oauth_client_secret": "s", "token": "rt"},
    )
    assert out["authenticator"] == "oauth" and out["oauth_client_id"] == "i" and "password" not in out
    assert env == {"DBTUI_SECRET_OAUTH_CLIENT_SECRET": "s", "DBTUI_SECRET_TOKEN": "rt"}
    pat, _ = profile("snowflake", {**base, "auth_method": "pat", "token": "t"})
    assert pat["authenticator"] == "programmatic_access_token" and "oauth_client_id" not in pat
    plain, _ = profile("snowflake", {**base, "password": "pw"})
    assert "authenticator" not in plain  # a password connection is unchanged
