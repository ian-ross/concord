from datetime import date

from concord.enums import Platform, Region, Sensor
from concord.products.base import DataProduct
from concord.time import TimeList


class SceneList(DataProduct):
    platform: Platform
    sensor: Sensor
    day: date
    region: Region
    scene_times: TimeList
