from pathlib import Path

import pytest
from concord.config import SystemConfig, _resolve_environment_values
from pydantic import BaseModel, ValidationError


@pytest.fixture
def config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CONCORD_API_TOKEN", "default-api-secret")
    monkeypatch.setenv("DB_PASSWORD", "default-database-secret")
    monkeypatch.setenv("HATCHET_DB_PASSWORD", "default-hatchet-secret")
    monkeypatch.setenv("SPACE_TRACK_PASSWORD", "default-space-track-secret")

    path = tmp_path / "concord.toml"
    path.write_text(
        """
tmp-dir = "/data/concord-scratch"

[storage.api]
api-url = "https://concord.mit.edu/api/v1"
api-token = "@CONCORD_API_TOKEN"

[storage.local]
file-root = "/data/concord"
db-host = "localhost"
db-port = 5432
db-password = "@DB_PASSWORD"

[workflows]
hatchet-db-password = "@HATCHET_DB_PASSWORD"

[services.space_track]
login = "iross@mit.edu"
password = "@SPACE_TRACK_PASSWORD"

[services.laads]
token = "@@abc123"

[services.gmn]
token = "@@CONCORD_API_TOKEN"
""".strip()
    )
    return path


def test_toml_data_is_parsed_into_typed_nested_models(config_file: Path):
    config = SystemConfig.from_toml(config_file)

    assert config.tmp_dir == Path("/data/concord-scratch")
    assert config.storage.api.api_url == "https://concord.mit.edu/api/v1"
    assert config.storage.local.file_root == Path("/data/concord")
    assert config.storage.local.db_port == 5432
    assert config.workflows.hatchet_db_host == "localhost"
    assert config.services.space_track.login == "iross@mit.edu"


def test_repository_local_config_matches_the_model(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("CONCORD_API_TOKEN", "api-secret")
    monkeypatch.setenv("CONCORD_DB_PASSWORD", "database-secret")
    monkeypatch.setenv("HATCHET_DB_PASSWORD", "hatchet-secret")
    monkeypatch.setenv("SPACETRACK_LOGIN", "iross@mit.edu")
    monkeypatch.setenv("SPACETRACK_PASSWORD", "space-track-secret")
    monkeypatch.setenv("LAADS_TOKEN", "laads-secret")
    monkeypatch.setenv("GMN_API_TOKEN", "gmn-secret")
    local_config = Path(__file__).parents[3] / "local-config.toml"

    config = SystemConfig.from_toml(local_config)

    assert config.storage.local.db_user == "concord"
    assert config.workflows.hatchet_db_database == "hatchet"
    assert config.services.gmn.token == "gmn-secret"


def test_environment_references_are_replaced_at_any_table_depth(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("CONCORD_API_TOKEN", "api-secret")
    monkeypatch.setenv("DB_PASSWORD", "database-secret")
    monkeypatch.setenv("SPACE_TRACK_PASSWORD", "space-track-secret")

    config = SystemConfig(config_file=config_file)

    assert config.storage.api.api_token == "api-secret"
    assert config.storage.local.db_password == "database-secret"
    assert config.services.space_track.password == "space-track-secret"


def test_doubled_at_sign_escapes_environment_references(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("abc123", "unexpected-value")

    config = SystemConfig(config_file=config_file)

    assert config.services.laads.token == "@abc123"
    assert config.services.gmn.token == "@CONCORD_API_TOKEN"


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
        "tmp-dir": "/tmp/concord",
        "storage": {
            "api": {
                "api-url": "https://concord.mit.edu/api/v1",
                "api-token": "@API_TOKEN",
            },
            "local": {
                "file-root": "/data/concord",
                "db-password": "database-secret",
            },
        },
        "workflows": {"hatchet-db-password": "hatchet-secret"},
        "services": {
            "space_track": {
                "login": "iross@mit.edu",
                "password": "space-track-secret",
            },
            "laads": {"token": "@@local-token"},
            "gmn": {"token": "gmn-secret"},
        },
    }

    config = SystemConfig(config_data=config_data)

    assert config.storage.api.api_url == "https://concord.mit.edu/api/v1"
    assert config.storage.api.api_token == "api-secret"
    assert config.services.laads.token == "@local-token"


def test_system_config_is_a_pydantic_model(config_file: Path):
    class LifespanData(BaseModel):
        config: SystemConfig

    config = SystemConfig.from_toml(config_file)
    lifespan = LifespanData(config=config)
    restored = LifespanData.model_validate(lifespan.model_dump())

    assert restored.config.model_dump() == config.model_dump()
    assert restored.config.storage.local.db_port == 5432


def test_unknown_configuration_keys_are_rejected(config_file: Path):
    config_data = SystemConfig.from_toml(config_file).config_data
    config_data["storage"]["local"]["db-potr"] = 5432

    with pytest.raises(ValidationError, match="db-potr"):
        SystemConfig(**config_data)


def test_file_or_data_is_required():
    with pytest.raises(ValueError, match="Configuration data is required"):
        SystemConfig()


def test_configuration_sources_cannot_be_combined(config_file: Path):
    with pytest.raises(ValueError, match="Only one of config_file or config_data"):
        SystemConfig(config_file=config_file, config_data={})

    with pytest.raises(ValueError, match="fields cannot be combined"):
        SystemConfig(config_file=config_file, tmp_dir="/tmp")


def test_config_file_and_serialized_data_are_exposed(config_file: Path):
    config = SystemConfig.from_toml(config_file)

    assert config.config_file == config_file
    assert config.config_data["tmp-dir"] == "/data/concord-scratch"
    assert config.config_data["storage"]["api"]["api-token"] == (
        "default-api-secret"
    )


def test_environment_resolution_recurses_into_lists(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LIST_SECRET", "resolved")

    assert _resolve_environment_values(["@LIST_SECRET", "@@literal", 3]) == [
        "resolved",
        "@literal",
        3,
    ]
