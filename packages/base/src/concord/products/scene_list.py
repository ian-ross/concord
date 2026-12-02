from datetime import date

from concord.enums import Platform, Sensor, Region
from concord.time import TimeList
from concord.products.base import DataProduct


class SceneList(DataProduct):
    platform: Platform
    sensor: Sensor
    day: date
    region: Region
    scene_times: TimeList
