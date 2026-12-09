import pytest
import yaml
from cryptography.fernet import Fernet

from app.connections.adapters import get_adapter, split_values
from app.connections.profiles import build_profiles
from app.connections.secrets import SecretBox, SecretsUnavailable
from app.runner.base import RunSpec
from app.runner.docker import DockerOptions, build_docker_command
from app.validation import check_dbt_command, check_git_branch, check_git_url, check_project_name, check_subdir


def spec(**kw):
    base = dict(
        run_id="abc",
        project_dir="/ws/abc/repo/shop",
        command=["build", "-s", "tag:daily"],
        image="img:1",
        profiles_dir="/ws/abc/profiles",
        env={"DBTUI_SECRET_PASSWORD": "s3cret"},
    )
    return RunSpec(**(base | kw))


def test_docker_command_mounts_and_never_leaks_secret_values():
    cmd = build_docker_command(spec(), DockerOptions(), user="1000:1000")
    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "/ws/abc/repo/shop:/workspace" in cmd
    assert "/ws/abc/profiles:/dbtui-profiles:ro" in cmd
    assert "DBT_PROFILES_DIR=/dbtui-profiles" in cmd
    assert cmd[cmd.index("--user") + 1] == "1000:1000"
    # cancel must reach dbt: an init process forwards signals, SIGINT is dbt's graceful stop
    assert "--init" in cmd and cmd[cmd.index("--stop-signal") + 1] == "SIGINT"
    assert "DBTUI_SECRET_PASSWORD" in cmd and not any("s3cret" in part for part in cmd)
    # dbt arguments come after the image, so they can never be read as docker options
    assert cmd[-4:] == ["img:1", "build", "-s", "tag:daily"]


def test_docker_command_is_hardened_by_default():
    cmd = build_docker_command(spec(), DockerOptions())
    assert "--read-only" in cmd and cmd[cmd.index("--cap-drop") + 1] == "ALL"
    assert cmd[cmd.index("--security-opt") + 1] == "no-new-privileges"
    assert cmd[cmd.index("--tmpfs") + 1].startswith("/tmp:rw,nosuid,nodev,")
    assert cmd[cmd.index("--pids-limit") + 1] == "512"
    assert cmd.index("--read-only") < cmd.index("img:1")  # docker options, before the image
    loose = build_docker_command(spec(), DockerOptions(hardened=False, pids=64))
    assert "--read-only" not in loose and "--cap-drop" not in loose
    assert loose[loose.index("--pids-limit") + 1] == "64"


def test_docker_command_network_only_when_set():
    assert "--network" not in build_docker_command(spec(), DockerOptions())
    cmd = build_docker_command(spec(), DockerOptions(network="host"))
    assert cmd[cmd.index("--network") + 1] == "host"


@pytest.mark.parametrize("name", ["shop", "a", "team-1_x"])
def test_valid_names(name):
    assert check_project_name(name) == name


@pytest.mark.parametrize("name", ["", "Shop", "-x", "../x", "a" * 65, "a b"])
def test_invalid_names(name):
    with pytest.raises(ValueError):
        check_project_name(name)


def test_git_url_rules():
    assert check_git_url("https://github.com/o/r.git", False)
    assert check_git_url("git@github.com:o/r.git", False)
    for bad in ["-uhttps://x", "/srv/repo", "file:///srv/repo", "ftp://x"]:
        with pytest.raises(ValueError):
            check_git_url(bad, allow_local=False)
    assert check_git_url("/srv/repo", allow_local=True)


@pytest.mark.parametrize("bad", ["-b", "a..b", "", "a b"])
def test_bad_branches(bad):
    with pytest.raises(ValueError):
        check_git_branch(bad)


def test_subdir_must_stay_inside_repo():
    assert check_subdir("/analytics/") == "analytics"
    assert check_subdir("") == ""
    assert check_subdir("./a") == "a"  # normalised, still inside the repo
    for bad in ["../etc", "a/../../b", "a/..", "a\\b"]:
        with pytest.raises(ValueError):
            check_subdir(bad)


def test_dbt_command_allowlist():
    assert check_dbt_command(["run", "--select", "x"])
    for bad in [[], ["rm"], ["--help"], ["run", "x" * 501]]:
        with pytest.raises(ValueError):
            check_dbt_command(bad)


def test_split_values_separates_secrets_and_rejects_unknown_and_jinja():
    pg = get_adapter("postgres")
    config, secrets = split_values(pg, {"host": "h", "port": "5433", "user": "u", "password": "p", "dbname": "d"})
    assert config == {"host": "h", "port": 5433, "user": "u", "dbname": "d"}
    assert secrets == {"password": "p"}
    with pytest.raises(ValueError):
        split_values(pg, {"hostt": "h"})
    with pytest.raises(ValueError):
        split_values(pg, {"host": "{{ env_var('DBTUI_SECRET_PASSWORD') }}"})
    with pytest.raises(ValueError):
        split_values(pg, {"port": "abc"})


def test_profiles_reference_secrets_by_env_var_only():
    pg = get_adapter("postgres")
    text, env = build_profiles(
        "shop", "qa", pg, {"host": "h", "user": "u", "dbname": "d"}, {"password": "s3cret"}, "analytics_qa", 4
    )
    assert "s3cret" not in text
    assert env == {"DBTUI_SECRET_PASSWORD": "s3cret"}
    out = yaml.safe_load(text)["shop"]
    assert out["target"] == "qa"
    target = out["outputs"]["qa"]
    assert target == {
        "type": "postgres",
        "host": "h",
        "port": 5432,
        "user": "u",
        "password": "{{ env_var('DBTUI_SECRET_PASSWORD') }}",
        "dbname": "d",
        "schema": "analytics_qa",
        "threads": 4,
    }


def test_secret_box_roundtrip_and_errors():
    key = Fernet.generate_key().decode()
    token = SecretBox(key).encrypt({"password": "p"})
    assert SecretBox(key).decrypt(token) == {"password": "p"}
    with pytest.raises(SecretsUnavailable):
        SecretBox(Fernet.generate_key().decode()).decrypt(token)
    with pytest.raises(SecretsUnavailable):
        SecretBox("").encrypt({"password": "p"})
    with pytest.raises(SecretsUnavailable):
        SecretBox("not-a-key")
