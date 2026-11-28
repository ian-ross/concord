from datetime import date

from pydantic import BaseModel

from concord.enums import Platform, Sensor
from concord.extent import Extent
from concord.time_range import TimeList


class SceneList(BaseModel):
    platform: Platform
    sensor: Sensor
    day: date
    region: Extent
    scene_times: TimeList
