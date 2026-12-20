import logging
from datetime import date, timedelta
from typing import cast

from concord.enums import Platform, Region, Sensor
from concord.products import SceneList
from concord.services import provide_services
from hatchet_sdk import Context
from pydantic import BaseModel

from .lifespan import Lifespan
from .client import hatchet

logger = logging.getLogger(__name__)


class SceneListInput(BaseModel):
    platform: Platform
    sensor: Sensor
    region: Region
    day: date


class SceneListOutput(BaseModel):
    success: bool


@hatchet.task(
    name='build_scene_list',
    input_validator=SceneListInput,
    execution_timeout=timedelta(minutes=5),
    schedule_timeout=timedelta(hours=3)
)
def build_scene_list(input: SceneListInput, ctx: Context) -> SceneListOutput:
    store = cast(Lifespan, ctx.lifespan).store
    config = cast(Lifespan, ctx.lifespan).config
    with provide_services(config):
        scene_list = SceneList.for_day(
            input.platform, input.sensor, input.region, input.day
        )
    store.put(scene_list)
    return SceneListOutput(success=True)
