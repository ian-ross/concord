from pathlib import Path

import pytest
from concord.config import SystemConfig


@pytest.fixture
def config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CONCORD_API_TOKEN", "default-api-secret")
    monkeypatch.setenv("DB_PASSWORD", "default-database-secret")
    monkeypatch.setenv("SPACE_TRACK_PASSWORD", "default-space-track-secret")

    path = tmp_path / "concord.toml"
    path.write_text(
        """
[storage.api]
api-url = "https://concord.mit.edu/api/v1"
api-token = "@CONCORD_API_TOKEN"
literal-at = "@@abc123"
escaped-token = "@@CONCORD_API_TOKEN"

[storage.local]
file-root = "/data/concord"
db-host = "localhost"
db-port = 5432
db-password = "@DB_PASSWORD"

[services.space_track]
login = "iross@mit.edu"
password = "@SPACE_TRACK_PASSWORD"
""".strip()
    )
    return path


def test_get_returns_nested_configuration_values(config_file: Path):
    config = SystemConfig(config_file=config_file)

    assert config.get("storage.api.api-url") == "https://concord.mit.edu/api/v1"
    assert config.get("storage.local.file-root") == "/data/concord"
    assert config.get("services.space_track.login") == "iross@mit.edu"


@pytest.mark.parametrize(
    "key",
    ["storage", "storage.api", "storage.local.db-port"],
)
def test_get_rejects_non_string_values(config_file: Path, key: str):
    config = SystemConfig(config_file=config_file)

    with pytest.raises(TypeError) as error:
        config.get(key)

    assert str(error.value) == f"Config value for {key} is not a string"


def test_get_returns_default_for_missing_keys_and_invalid_paths(config_file: Path):
    config = SystemConfig(config_file=config_file)
    default = object()

    assert config.get("storage.missing", default) is default
    assert config.get("storage.api.api-url.path", default) is default
    assert config.get("missing", default) is default


@pytest.mark.parametrize(
    "key",
    ["storage.missing", "storage.api.api-url.path", "missing"],
)
def test_get_raises_for_missing_keys_without_a_default(
    config_file: Path, key: str
):
    config = SystemConfig(config_file=config_file)

    with pytest.raises(KeyError) as error:
        config.get(key)

    assert error.value.args == (key,)


def test_get_raises_when_default_is_explicitly_none(config_file: Path):
    config = SystemConfig(config_file=config_file)

    with pytest.raises(KeyError) as error:
        config.get("missing", None)

    assert error.value.args == ("missing",)


def test_environment_references_are_replaced_at_any_table_depth(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("CONCORD_API_TOKEN", "api-secret")
    monkeypatch.setenv("DB_PASSWORD", "database-secret")
    monkeypatch.setenv("SPACE_TRACK_PASSWORD", "space-track-secret")

    config = SystemConfig(config_file=config_file)

    assert config.get("storage.api.api-token") == "api-secret"
    assert config.get("storage.local.db-password") == "database-secret"
    assert config.get("services.space_track.password") == "space-track-secret"


def test_doubled_at_sign_escapes_environment_references(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("abc123", "unexpected-value")

    config = SystemConfig(config_file=config_file)

    assert config.get("storage.api.literal-at") == "@abc123"
    assert config.get("storage.api.escaped-token") == "@CONCORD_API_TOKEN"


def test_missing_environment_references_raise_an_error(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
):
    contents = config_file.read_text().replace("@DB_PASSWORD", "@DB_PASWORD")
    config_file.write_text(contents)
    monkeypatch.delenv("DB_PASWORD", raising=False)

    with pytest.raises(
        ValueError, match="Environment variable 'DB_PASWORD' is not set"
    ):
        SystemConfig(config_file=config_file)


def test_configuration_data_can_be_passed_directly(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("API_TOKEN", "api-secret")
    config_data = {
        "storage": {
            "api": {
                "api-url": "https://concord.mit.edu/api/v1",
                "api-token": "@API_TOKEN",
                "literal-at": "@@local-token",
            }
        }
    }

    config = SystemConfig(config_data=config_data)

    assert config.get("storage.api.api-url") == "https://concord.mit.edu/api/v1"
    assert config.get("storage.api.api-token") == "api-secret"
    assert config.get("storage.api.literal-at") == "@local-token"


def test_file_or_data_is_required():
    with pytest.raises(
        ValueError, match="Either config_file or config_data must be provided"
    ):
        SystemConfig()
