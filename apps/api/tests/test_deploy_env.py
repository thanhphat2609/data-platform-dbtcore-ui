"""scripts/render_prod_env.py: the Deploy workflow's .env comes only from secrets and variables, safely."""

import importlib.util
import json
import os
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("render_prod_env", ROOT / "scripts" / "render_prod_env.py")
render_prod_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render_prod_env)

EXAMPLE = ROOT / "infrastructure" / "prod" / ".env.example"
SECRETS = {"DBTUI_API_TOKENS": "tok", "DBTUI_SECRET_KEY": "a_b-c=", "POSTGRES_PASSWORD": "abc123"}
VARS = {"DOMAIN": "dbt.example.com"}


def run(tmp_path, monkeypatch, secrets=SECRETS, variables=VARS, extra=()):
    out = tmp_path / "prod.env"
    monkeypatch.setenv("SECRETS_JSON", json.dumps(secrets))
    monkeypatch.setenv("VARS_JSON", json.dumps(variables))
    return render_prod_env.main([str(EXAMPLE), str(out), *extra]), out


def test_renders_values_from_secrets_and_variables(tmp_path, monkeypatch):
    code, out = run(tmp_path, monkeypatch, extra=["--set=API_IMAGE=dbtui-api:abc"])
    assert code == 0
    text = out.read_text()
    assert "DOMAIN='dbt.example.com'" in text
    assert "DBTUI_SECRET_KEY='a_b-c='" in text
    assert "API_IMAGE='dbtui-api:abc'" in text
    # the example's own values are never copied, and empty optional keys are left out
    assert "ghcr.io/thanhphat2609" not in text
    assert "DBTUI_GITHUB_WEBHOOK_SECRET" not in text


def test_the_file_is_private(tmp_path, monkeypatch):
    _, out = run(tmp_path, monkeypatch)
    assert stat.S_IMODE(os.stat(out).st_mode) == 0o600


def test_missing_required_values_are_all_listed_without_values(tmp_path, monkeypatch, capsys):
    code, out = run(tmp_path, monkeypatch, secrets={"POSTGRES_PASSWORD": "abc"}, variables={})
    err = capsys.readouterr().err
    assert code == 1 and not out.exists()
    for key in ("DOMAIN", "DBTUI_API_TOKENS", "DBTUI_SECRET_KEY"):
        assert key in err


def test_a_sensitive_key_in_variables_is_refused(tmp_path, monkeypatch, capsys):
    code, _ = run(
        tmp_path,
        monkeypatch,
        secrets={"DBTUI_API_TOKENS": "t", "POSTGRES_PASSWORD": "p1"},
        variables={**VARS, "DBTUI_SECRET_KEY": "visible-in-logs"},
    )
    err = capsys.readouterr().err
    assert code == 1 and "DBTUI_SECRET_KEY is a variable" in err
    assert "visible-in-logs" not in err


@pytest.mark.parametrize("bad", ["it's", "two\nlines"])
def test_values_the_env_file_cannot_hold_are_refused(tmp_path, monkeypatch, capsys, bad):
    code, _ = run(tmp_path, monkeypatch, secrets={**SECRETS, "DBTUI_API_TOKENS": bad})
    err = capsys.readouterr().err
    assert code == 1 and "DBTUI_API_TOKENS" in err and bad not in err


def test_the_database_password_must_be_url_safe(tmp_path, monkeypatch, capsys):
    code, _ = run(tmp_path, monkeypatch, secrets={**SECRETS, "POSTGRES_PASSWORD": "p@ss/word"})
    assert code == 1 and "POSTGRES_PASSWORD must be letters and digits" in capsys.readouterr().err


def test_every_key_the_compose_file_requires_is_rendered(tmp_path, monkeypatch):
    code, out = run(tmp_path, monkeypatch, extra=["--set=API_IMAGE=a:1", "--set=WEB_IMAGE=w:1"])
    assert code == 0
    for key in ("DOMAIN", "API_IMAGE", "WEB_IMAGE", "DBTUI_API_TOKENS", "DBTUI_SECRET_KEY", "POSTGRES_PASSWORD"):
        assert f"{key}='" in out.read_text()
