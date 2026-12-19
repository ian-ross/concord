from __future__ import annotations

from datetime import date

from concord.enums import Platform, Region, Sensor
from concord.time import TimeList
from concord.versions import Versions
from concord.instruments.utils import required_channels

from .base import DataProduct


class SceneList(DataProduct):
    platform: Platform
    sensor: Sensor
    region: Region
    day: date
    scene_times: TimeList

    def __len__(self):
        return len(self.scene_times)

    @classmethod
    def for_day(
            cls,
            platform: Platform,
            sensor: Sensor,
            region: Region,
            day: date,
            versions: Versions | None = None
    ) -> SceneList:
        if versions is None:
            versions = Versions.current()
        channels = required_channels(sensor, versions)
        scene_times: TimeList | None = None
        match sensor:
            case Sensor.ABI:
                from concord.instruments.goes_abi import list_scenes
                scene_times = list_scenes(platform, region, day, channels)
            case Sensor.VIIRS:
                # from concord.instruments.viirs import list_scenes
                # scene_times = list_scenes(platform, region, day, channels)
                raise NotImplementedError('VIIRS scene list not implemented yet')
            case _:
                raise ValueError(f'Unsupported sensor: {sensor}')
        return SceneList(
            platform=platform,
            sensor=sensor,
            region=region,
            day=day,
            scene_times=scene_times
        )
