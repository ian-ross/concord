import os
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr
from sqlalchemy.engine import URL


class ConfigModel(BaseModel):
    """Base class for typed sections of the system configuration."""

    model_config = ConfigDict(extra='forbid', populate_by_name=True)


class StorageApiConfig(ConfigModel):
    api_url: str = Field(alias='api-url')
    api_token: str = Field(alias='api-token')


class StorageLocalConfig(ConfigModel):
    file_root: Path = Field(alias='file-root')
    db_host: str = Field(default='localhost', alias='db-host')
    db_port: int = Field(default=5432, alias='db-port')
    db_user: str = Field(default='concord', alias='db-user')
    db_password: str = Field(alias='db-password')
    db_database: str = Field(default='concord', alias='db-database')

    @property
    def db_url(self) -> URL:
        return URL.create(
            drivername='postgresql',
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_database,
        )


class StorageConfig(ConfigModel):
    api: StorageApiConfig
    local: StorageLocalConfig


class WorkflowConfig(ConfigModel):
    hatchet_db_host: str = Field(default='localhost', alias='hatchet-db-host')
    hatchet_db_port: int = Field(default=5432, alias='hatchet-db-port')
    hatchet_db_user: str = Field(default='hatchet', alias='hatchet-db-user')
    hatchet_db_password: str = Field(alias='hatchet-db-password')
    hatchet_db_database: str = Field(default='hatchet', alias='hatchet-db-database')


class SpaceTrackConfig(ConfigModel):
    login: str
    password: str


class LAADSConfig(ConfigModel):
    token: str


class GMNConfig(ConfigModel):
    token: str


class ServicesConfig(ConfigModel):
    space_track: SpaceTrackConfig
    laads: LAADSConfig
    gmn: GMNConfig


def _resolve_environment_values(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _resolve_environment_values(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_resolve_environment_values(item) for item in value]
    if isinstance(value, str) and value.startswith('@@'):
        return value[1:]
    if isinstance(value, str) and value.startswith('@'):
        environment_name = value[1:]
        try:
            return os.environ[environment_name]
        except KeyError as error:
            raise ValueError(
                f'Environment variable {environment_name!r} is not set'
            ) from error
    return value


class SystemConfig(ConfigModel):
    """Validated Concord configuration loaded from TOML or Python data."""

    tmp_dir: Path = Field(alias='tmp-dir')
    storage: StorageConfig
    workflows: WorkflowConfig
    services: ServicesConfig

    _config_file: Path | None = PrivateAttr(default=None)

    def __init__(
        self,
        config_file: Path | None = None,
        *,
        config_data: Mapping[str, Any] | None = None,
        **data: Any,
    ) -> None:
        if config_file is not None and config_data is not None:
            raise ValueError('Only one of config_file or config_data may be provided')
        if (config_file is not None or config_data is not None) and data:
            raise ValueError(
                'Configuration fields cannot be combined with config_file or '
                'config_data'
            )

        if config_file is not None:
            with config_file.open('rb') as file:
                raw_data = tomllib.load(file)
            model_data = _resolve_environment_values(raw_data)
        elif config_data is not None:
            model_data = _resolve_environment_values(dict(config_data))
        elif data:
            model_data = data
        else:
            raise ValueError('Configuration data is required')

        super().__init__(**model_data)
        self._config_file = config_file

    @classmethod
    def from_toml(cls, config_file: Path) -> Self:
        return cls(config_file=config_file)

    @property
    def config_file(self) -> Path | None:
        return self._config_file

    @property
    def config_data(self) -> dict[str, Any]:
        return self.model_dump(mode='json', by_alias=True)
