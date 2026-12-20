from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from concord.config import SystemConfig
from concord.dependencies import MissingDependencyError, dependency, provide
from concord.services import (
    CameraArchive,
    LAADSClient,
    TLEDatabase,
    provide_services,
)


@pytest.fixture
def config(tmp_path: Path) -> SystemConfig:
    result = Mock(spec=SystemConfig)
    result.tmp_dir = tmp_path
    result.services = SimpleNamespace(
        gmn=SimpleNamespace(token="gmn-token"),
        laads=SimpleNamespace(token="laads-token"),
        space_track=SimpleNamespace(login="user", password="password"),
    )
    return result


def test_provide_services_registers_configured_clients(
    config: SystemConfig,
    monkeypatch: pytest.MonkeyPatch,
):
    tle_database = Mock(spec=TLEDatabase)
    from_config = Mock(return_value=tle_database)
    monkeypatch.setattr(TLEDatabase, "from_config", from_config)

    with provide_services(config):
        camera_archive = dependency(CameraArchive)
        laads = dependency(LAADSClient)
        database = dependency(TLEDatabase)
        db_path = from_config.call_args.args[0]

        assert camera_archive.token == "gmn-token"
        assert laads.token == "laads-token"
        assert database is tle_database
        assert db_path.name == "tle.db"
        assert db_path.parent.parent == config.tmp_dir
        assert db_path.parent.is_dir()
        from_config.assert_called_once_with(db_path, config)

    assert not db_path.parent.exists()
    for service_type in (CameraArchive, LAADSClient, TLEDatabase):
        with pytest.raises(MissingDependencyError):
            dependency(service_type)


def test_provide_services_restores_existing_bindings_after_an_exception(
    config: SystemConfig,
    monkeypatch: pytest.MonkeyPatch,
):
    old_camera = Mock(spec=CameraArchive)
    old_laads = Mock(spec=LAADSClient)
    old_database = Mock(spec=TLEDatabase)
    new_database = Mock(spec=TLEDatabase)
    from_config = Mock(return_value=new_database)
    monkeypatch.setattr(TLEDatabase, "from_config", from_config)
    temporary_directory: Path | None = None

    with provide({
        CameraArchive: old_camera,
        LAADSClient: old_laads,
        TLEDatabase: old_database,
    }):
        with pytest.raises(RuntimeError, match="stop"), provide_services(config):
            temporary_directory = from_config.call_args.args[0].parent
            assert dependency(CameraArchive) is not old_camera
            assert dependency(LAADSClient) is not old_laads
            assert dependency(TLEDatabase) is new_database
            raise RuntimeError("stop")

        assert dependency(CameraArchive) is old_camera
        assert dependency(LAADSClient) is old_laads
        assert dependency(TLEDatabase) is old_database

    assert temporary_directory is not None
    assert not temporary_directory.exists()


def test_provide_services_removes_the_temporary_directory_if_setup_fails(
    config: SystemConfig,
    monkeypatch: pytest.MonkeyPatch,
):
    temporary_directories = []

    def fail(db_path: Path, passed_config: SystemConfig):
        assert passed_config is config
        temporary_directories.append(db_path.parent)
        raise RuntimeError("database setup failed")

    monkeypatch.setattr(TLEDatabase, "from_config", fail)

    with pytest.raises(
        RuntimeError, match="database setup failed"
    ), provide_services(config):
        pytest.fail("the service context should not be entered")

    assert len(temporary_directories) == 1
    assert not temporary_directories[0].exists()
