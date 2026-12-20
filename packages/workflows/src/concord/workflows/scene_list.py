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
    platform: Platform | list[Platform]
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
    if not isinstance(input.platform, list):
        input.platform = [input.platform]
    with provide_services(config):
        for platform in input.platform:
            logger.info(
                'Building scene list for: %s %s @ %s (%s)',
                platform.value, input.sensor.value, input.day, input.region.value
            )
            store.put(
                SceneList.for_day(
                    platform, input.sensor, input.region, input.day
                )
            )
    return SceneListOutput(success=True)
