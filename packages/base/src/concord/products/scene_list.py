from __future__ import annotations

from datetime import date

from concord.enums import Platform, Region, Sensor
from concord.products.base import DataProduct
from concord.time import TimeList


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
            day: date
    ) -> SceneList:
        scene_times: TimeList | None = None
        match sensor:
            case Sensor.ABI:
                import concord.instruments.goes_abi.data as goes_abi
                scene_times = goes_abi.list_scenes(platform, region, day)
            case Sensor.VIIRS:
                # import concord.instruments.viirs.data as viirs
                # scene_times = viirs.list_scenes(platform, region, day)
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
