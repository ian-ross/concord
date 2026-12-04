import os
import tomllib
from pathlib import Path


class SystemConfig:
    def __init__(
            self,
            config_file: Path | None = None,
            config_data: dict | None = None
    ):
        self.config_file = config_file
        if config_data is not None:
            self.config_data = config_data
        elif config_file is not None:
            with open(config_file, 'rb') as f:
                self.config_data = tomllib.load(f)
        else:
            raise ValueError('Either config_file or config_data must be provided')
        self._fill_environment_values(self.config_data)

    def get(self, key: str, default=None) -> str:
        key_parts = key.split('.')
        value = self.config_data
        for part in key_parts:
            if isinstance(value, dict) and part in value:
                value = value[part]
            elif default is None:
                raise KeyError(key)
            else:
                return default
        if not isinstance(value, str):
            raise TypeError(f'Config value for {key} is not a string')
        return value

    def _fill_environment_values(self, config_data):
        for key, value in config_data.items():
            if isinstance(value, dict):
                self._fill_environment_values(value)
            elif isinstance(value, str) and value.startswith('@@'):
                config_data[key] = value[1:]
            elif isinstance(value, str) and value.startswith('@'):
                environment_name = value[1:]
                try:
                    config_data[key] = os.environ[environment_name]
                except KeyError as error:
                    raise ValueError(
                        f'Environment variable {environment_name!r} is not set'
                    ) from error
