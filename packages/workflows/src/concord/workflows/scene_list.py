from datetime import date
from typing import cast

from concord.enums import Platform, Region, Sensor
from concord.products import SceneList
from hatchet_sdk import Context, Hatchet
from pydantic import BaseModel

from .lifespan import Lifespan

hatchet = Hatchet()


class SceneListInput(BaseModel):
    platform: Platform
    sensor: Sensor
    region: Region
    day: date


class SceneListOutput(BaseModel):
    success: bool


@hatchet.task(name='build_scene_list', input_validator=SceneListInput)
async def build_scene_list(input: SceneListInput, ctx: Context) -> SceneListOutput:
    store = cast(Lifespan, ctx.lifespan).store
    scene_list = SceneList.for_day(
        input.platform, input.sensor, input.region, input.day
    )
    store.put(scene_list)
    return SceneListOutput(success=True)
