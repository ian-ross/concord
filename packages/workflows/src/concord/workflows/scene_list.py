import logging
from datetime import date, timedelta
from typing import cast

from concord.enums import Platform, Region, Sensor
from concord.products import SceneList
from concord.services import provide_services
from concord.versions import Versions
from hatchet_sdk import Context
from pydantic import BaseModel

from .client import hatchet
from .lifespan import Lifespan

logger = logging.getLogger(__name__)


class SceneListInput(BaseModel):
    platform: Platform | list[Platform]
    sensor: Sensor
    region: Region
    day: date
    versions: Versions | None = None


class SceneListOutput(BaseModel):
    success: bool


@hatchet.task(
    name='build_scene_list',
    input_validator=SceneListInput,
    execution_timeout=timedelta(minutes=5),
    schedule_timeout=timedelta(hours=3)
)
def build_scene_list(task_input: SceneListInput, ctx: Context) -> SceneListOutput:
    store = cast(Lifespan, ctx.lifespan).store
    config = cast(Lifespan, ctx.lifespan).config
    if not isinstance(task_input.platform, list):
        task_input.platform = [task_input.platform]
    with provide_services(config):
        for platform in task_input.platform:
            logger.info(
                'Building scene list for: %s %s @ %s (%s)',
                platform.value,
                task_input.sensor.value,
                task_input.day,
                task_input.region.value
            )
            store.put(
                SceneList.for_day(
                    platform,
                    task_input.sensor,
                    task_input.region,
                    task_input.day,
                    task_input.versions
                )
            )
    return SceneListOutput(success=True)
