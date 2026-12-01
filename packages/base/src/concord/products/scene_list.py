from datetime import date

from concord.enums import Platform, Sensor
from concord.extent import Extent
from concord.time import TimeList
from pydantic import BaseModel


class SceneList(BaseModel):
    platform: Platform
    sensor: Sensor
    day: date
    region: Extent
    scene_times: TimeList
