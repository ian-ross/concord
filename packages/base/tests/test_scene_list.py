from datetime import date
from unittest.mock import Mock

import pytest
from concord.enums import Platform, Region, Sensor
from concord.instruments import goes_abi, viirs
from concord.products import SceneList
from concord.products import scene_list as scene_list_module
from concord.time import TimeList, utc_datetime
from concord.versions import VersionedComponent, Versions


def scene_versions() -> Versions:
    return Versions({
        VersionedComponent.BASE_COMPOSITE_NAMES: 'ash,human',
        VersionedComponent.GOES_ABI_DETECTION_MODEL: 'model',
    })


def test_scene_list_for_day_loads_abi_scenes(monkeypatch):
    day = date(2026, 1, 2)
    times = TimeList([utc_datetime(2026, 1, 2, 3)])
    channels = {'C13', 'C15'}
    required = Mock(return_value=channels)
    list_scenes = Mock(return_value=times)
    monkeypatch.setattr(scene_list_module, 'required_channels', required)
    monkeypatch.setattr(goes_abi, 'list_scenes', list_scenes)
    versions = scene_versions()

    result = SceneList.for_day(
        Platform.GOES_19,
        Sensor.ABI,
        Region.GOES_ABI_CONUS,
        day,
        versions,
    )

    assert len(result) == 1
    assert result.scene_times is times
    assert result.versions == Versions.current()
    required.assert_called_once_with(Sensor.ABI, versions)
    list_scenes.assert_called_once_with(
        Platform.GOES_19,
        Region.GOES_ABI_CONUS,
        day,
        channels,
    )


def test_scene_list_for_day_loads_viirs_scenes_and_uses_current_versions(
    monkeypatch,
):
    day = date(2026, 1, 2)
    versions = scene_versions()
    times = TimeList([utc_datetime(2026, 1, 2, 3)])
    channels = {'M14', 'M15'}
    current = Mock(return_value=versions)
    required = Mock(return_value=channels)
    list_scenes = Mock(return_value=times)
    monkeypatch.setattr(scene_list_module.Versions, 'current', current)
    monkeypatch.setattr(scene_list_module, 'required_channels', required)
    monkeypatch.setattr(viirs, 'list_scenes', list_scenes)

    result = SceneList.for_day(
        Platform.NOAA_20,
        Sensor.VIIRS,
        Region.CONCORD_CONUS,
        day,
    )

    assert result.scene_times is times
    current.assert_called_once_with()
    required.assert_called_once_with(Sensor.VIIRS, versions)
    list_scenes.assert_called_once_with(
        Platform.NOAA_20,
        Region.CONCORD_CONUS,
        day,
        channels,
    )


def test_scene_list_for_day_rejects_unsupported_sensors():
    with pytest.raises(ValueError, match='Unsupported sensor'):
        SceneList.for_day(
            Platform.GMN_CAMERA,
            Sensor.CAMERA,
            Region.CONCORD_CONUS,
            date(2026, 1, 2),
            scene_versions(),
        )
